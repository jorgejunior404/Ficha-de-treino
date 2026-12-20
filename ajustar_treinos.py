from sqlalchemy import text
from db import engine

MAPA = {"Segunda%": "Push", "Terça%": "Pull", "Quarta%": "Legs A",
        "Quinta%": "Upper", "Sexta%": "Lower B"}

with engine.begin() as c:
    for padrao, novo in MAPA.items():
        r = c.execute(text("UPDATE sessoes SET treino = :novo WHERE treino LIKE :p"),
                      {"novo": novo, "p": padrao})
        print(f"{padrao} → {novo}: {r.rowcount} sessões")