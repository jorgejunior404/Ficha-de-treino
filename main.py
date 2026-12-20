from collections import defaultdict
from datetime import date
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import json, pathlib
from sqlalchemy import text, bindparam
from sqlalchemy.orm import Session
from db import get_db, registrar, Serie, Exercicio

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

class RegistroIn(BaseModel):
    data: date
    treino: str
    exercicio: str
    carga: float
    repeticoes: int | None = None
    rpe: float | None = None
    grupo_muscular: str | None = None

def F(de: date | None = None, ate: date | None = None, treino: str | None = None,
      grupo: str | None = None, exercicio: str | None = None):
    w, p = ["1=1"], {}
    if de:        w.append("data >= :de");            p["de"] = de.isoformat()
    if ate:       w.append("data <= :ate");           p["ate"] = ate.isoformat()
    if treino:    w.append("treino = :treino");       p["treino"] = treino
    if grupo:     w.append("grupo_muscular = :grupo"); p["grupo"] = grupo
    if exercicio: w.append("exercicio = :exercicio"); p["exercicio"] = exercicio
    return " AND ".join(w), p

def q(db, sql, p):
    return [dict(r) for r in db.execute(text(sql), p).mappings().all()]

def to_date(d):
    return date.fromisoformat(d) if isinstance(d, str) else d

def semana(d):
    iso = to_date(d).isocalendar()
    return f"{iso.year}-S{iso.week:02d}"

# ---------- CRUD ----------
@app.post("/treinos")
def criar(registros: list[RegistroIn], db: Session = Depends(get_db)):
    for r in registros:
        registrar(db, r.data, r.treino, r.exercicio, r.carga, r.repeticoes, r.rpe, r.grupo_muscular)
    db.commit()
    return {"recebidos": len(registros)}

@app.get("/treinos")
def listar(f=Depends(F), limit: int = 200, db: Session = Depends(get_db)):
    w, p = f
    return q(db, f"SELECT * FROM v_series WHERE {w} ORDER BY data DESC, serie_id DESC LIMIT {int(limit)}", p)

@app.put("/series/{id}")
def atualizar_serie(id: int, carga: float, repeticoes: int | None = None,
                    rpe: float | None = None, db: Session = Depends(get_db)):
    s = db.get(Serie, id)
    if not s: raise HTTPException(404, "Série não encontrada")
    s.carga, s.repeticoes, s.rpe = carga, repeticoes, rpe
    db.commit()
    return {"atualizada": id}

@app.delete("/series/{id}")
def deletar_serie(id: int, db: Session = Depends(get_db)):
    s = db.get(Serie, id)
    if not s: raise HTTPException(404, "Série não encontrada")
    db.delete(s); db.commit()
    return {"removida": id}

@app.patch("/exercicios/{id}")
def definir_grupo(id: int, grupo_muscular: str, db: Session = Depends(get_db)):
    e = db.get(Exercicio, id)
    if not e: raise HTTPException(404, "Exercício não encontrado")
    e.grupo_muscular = grupo_muscular
    db.commit()
    return {"id": id, "grupo_muscular": grupo_muscular}

# ---------- OPÇÕES PARA OS FILTROS ----------
@app.get("/filtros")
def filtros(db: Session = Depends(get_db)):
    return {
        "exercicios": [r[0] for r in db.execute(text("SELECT nome FROM exercicios ORDER BY 1"))],
        "treinos":    [r[0] for r in db.execute(text("SELECT DISTINCT treino FROM sessoes ORDER BY 1"))],
        "grupos":     [r[0] for r in db.execute(text(
            "SELECT DISTINCT grupo_muscular FROM exercicios WHERE grupo_muscular IS NOT NULL ORDER BY 1"))],
    }

# ---------- MÉTRICAS ----------
@app.get("/metricas/resumo")
def resumo(f=Depends(F), db: Session = Depends(get_db)):
    w, p = f
    return q(db, f"""
        SELECT COUNT(*) AS series, COUNT(DISTINCT sessao_id) AS sessoes,
               COUNT(DISTINCT exercicio) AS exercicios,
               ROUND(SUM(volume)) AS volume_total,
               MIN(data) AS primeiro, MAX(data) AS ultimo
        FROM v_series WHERE {w}""", p)[0]

@app.get("/metricas/prs")
def prs(f=Depends(F), db: Session = Depends(get_db)):
    w, p = f
    return q(db, f"""
        SELECT exercicio, grupo_muscular, MAX(carga) AS pr_carga,
               ROUND(CAST(MAX(rm_estimado) AS NUMERIC), 1) AS rm_estimado, COUNT(*) AS series
        FROM v_series WHERE {w} GROUP BY exercicio, grupo_muscular
        ORDER BY pr_carga DESC""", p)

@app.get("/metricas/evolucao")
def evolucao(f=Depends(F), db: Session = Depends(get_db)):
    w, p = f
    return q(db, f"""
        SELECT data, exercicio, MAX(carga) AS carga,
               ROUND(CAST(MAX(rm_estimado) AS NUMERIC), 1) AS rm_estimado, SUM(volume) AS volume
        FROM v_series WHERE {w} GROUP BY data, exercicio ORDER BY data""", p)

@app.get("/metricas/progresso")
def progresso(f=Depends(F), db: Session = Depends(get_db)):
    w, p = f
    rows = q(db, f"""
        WITH diario AS (
            SELECT exercicio, data, MAX(carga) AS carga FROM v_series WHERE {w}
            GROUP BY exercicio, data),
        r AS (
            SELECT exercicio, carga,
                   ROW_NUMBER() OVER (PARTITION BY exercicio ORDER BY data) AS a,
                   ROW_NUMBER() OVER (PARTITION BY exercicio ORDER BY data DESC) AS d
            FROM diario)
        SELECT exercicio,
               MAX(CASE WHEN a = 1 THEN carga END) AS inicial,
               MAX(CASE WHEN d = 1 THEN carga END) AS atual
        FROM r GROUP BY exercicio""", p)
    for r in rows:
        r["ganho_pct"] = round((r["atual"] - r["inicial"]) / r["inicial"] * 100, 1) if r["inicial"] else None
    return sorted(rows, key=lambda r: r["ganho_pct"] or 0, reverse=True)

@app.get("/metricas/semanal")
def semanal(f=Depends(F), db: Session = Depends(get_db)):
    w, p = f
    rows = q(db, f"SELECT data, COUNT(DISTINCT sessao_id) AS sessoes, SUM(volume) AS volume "
                 f"FROM v_series WHERE {w} GROUP BY data", p)
    agg = defaultdict(lambda: {"treinos": 0, "volume": 0})
    for r in rows:
        s = semana(r["data"])
        agg[s]["treinos"] += r["sessoes"]
        agg[s]["volume"] += r["volume"] or 0
    return [{"semana": k, **v} for k, v in sorted(agg.items())]

@app.get("/metricas/calendario")
def calendario(f=Depends(F), db: Session = Depends(get_db)):
    w, p = f
    return q(db, f"SELECT data, COUNT(*) AS series FROM v_series WHERE {w} GROUP BY data ORDER BY data", p)

@app.get("/metricas/grupos")
def grupos(f=Depends(F), db: Session = Depends(get_db)):
    w, p = f
    return q(db, f"""
        SELECT COALESCE(grupo_muscular, 'Sem grupo') AS grupo,
               COUNT(*) AS series, ROUND(SUM(volume)) AS volume
        FROM v_series WHERE {w} GROUP BY 1 ORDER BY series DESC""", p)
FICHA = json.loads((pathlib.Path(__file__).parent / "ficha.json").read_text(encoding="utf-8"))["treinos"]

@app.get("/ficha")
def ficha():
    return [{"nome": t["nome"], "dia": t["dia"], "titulo": t["titulo"],
             "obs": t.get("obs"), "exercicios": len(t["itens"])} for t in FICHA]

@app.get("/plano")
def plano(treino: str, db: Session = Depends(get_db)):
    t = next((x for x in FICHA if x["nome"] == treino), None)
    if not t:
        return {"treino": treino, "titulo": treino, "obs": None, "itens": []}
    nomes = [i["exercicio"] for i in t["itens"]]
    rows = db.execute(
        text("SELECT exercicio, carga, repeticoes, data FROM v_series "
             "WHERE exercicio IN :n ORDER BY data DESC, serie_id DESC")
        .bindparams(bindparam("n", expanding=True)), {"n": nomes}).mappings().all()
    ultima = {}
    for r in rows:
        ultima.setdefault(r["exercicio"], r)      # primeira ocorrência = a mais recente
    itens = []
    for i in t["itens"]:
        u = ultima.get(i["exercicio"])
        itens.append({**i, "carga": u["carga"] if u else None,
                      "repeticoes": u["repeticoes"] if u else None,
                      "ultima": str(u["data"]) if u else None})
    return {"treino": t["nome"], "titulo": t["titulo"], "obs": t.get("obs"), "itens": itens}
app.mount("/", StaticFiles(directory="static", html=True), name="static")