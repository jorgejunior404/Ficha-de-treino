import base64, json, os
from datetime import datetime
import gspread
from db import SessionLocal, Sessao, registrar

if os.getenv("GOOGLE_CREDENTIALS_B64"):
    gc = gspread.service_account_from_dict(json.loads(base64.b64decode(os.environ["GOOGLE_CREDENTIALS_B64"])))
else:
    gc = gspread.service_account(filename="credentials.json")

MAPA = [("segunda", "Push"), ("terça", "Pull"), ("terca", "Pull"),
        ("quarta", "Legs A"), ("quinta", "Upper"), ("sexta", "Lower B")]

def norm_treino(t):
    t = t.strip()
    for pref, nome in MAPA:
        if t.lower().startswith(pref):
            return nome
    return t

def parse_data(s):
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(s.strip(), fmt).date()
        except ValueError:
            pass

linhas = gc.open("Ficha de treino").sheet1.get_all_values()
print("linhas lidas na planilha:", len(linhas))
for l in linhas[:3]:
    print("amostra:", l)

db = SessionLocal()
existentes = {(s.data, s.treino) for s in db.query(Sessao)}
ok = puladas = ignoradas = 0
exemplos = []

for l in linhas:
    if len(l) < 4:
        ignoradas += 1
        continue
    d = parse_data(l[0])
    try:
        carga = float(str(l[3]).replace(",", "."))
    except ValueError:
        carga = None
    if not d or carga is None:
        ignoradas += 1
        if len(exemplos) < 5:
            exemplos.append(l)
        continue
    treino = norm_treino(l[1])
    if (d, treino) in existentes:
        puladas += 1
        continue
    registrar(db, d, treino, l[2], carga)
    ok += 1

db.commit()
print(f"Séries migradas: {ok} | já existiam no banco: {puladas} | ignoradas: {ignoradas}")
for e in exemplos:
    print("ignorada:", e)