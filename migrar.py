import base64, json, os
from datetime import datetime
import gspread
from db import SessionLocal, Serie, Sessao, Exercicio, registrar

if os.getenv("GOOGLE_CREDENTIALS_B64"):
    gc = gspread.service_account_from_dict(json.loads(base64.b64decode(os.environ["GOOGLE_CREDENTIALS_B64"])))
else:
    gc = gspread.service_account(filename="credentials.json")

def parse_data(s):
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(s.strip(), fmt).date()
        except ValueError:
            pass

db = SessionLocal()
db.query(Serie).delete(); db.query(Sessao).delete(); db.query(Exercicio).delete()

ok = ignoradas = 0
for l in gc.open("Ficha de treino").sheet1.get_all_values():
    if len(l) < 4:
        continue
    d = parse_data(l[0])
    try:
        carga = float(str(l[3]).replace(",", "."))
    except ValueError:
        carga = None
    if not d or carga is None:
        ignoradas += 1
        continue
    registrar(db, d, l[1], l[2], carga)
    ok += 1
db.commit()
print(f"Séries migradas: {ok} | ignoradas: {ignoradas}")