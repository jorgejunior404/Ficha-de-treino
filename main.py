import json
import os
import gspread
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

app = FastAPI()

if os.path.exists("/etc/secrets/credentials.json"):
    gc = gspread.service_account(filename="/etc/secrets/credentials.json")
else:
    gc = gspread.service_account(filename="credentials.json")
planilha = gc.open("Ficha de treino").sheet1

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

class Registro(BaseModel):
    data: str
    treino: str
    exercicio: str
    carga: float

@app.post("/treinos")
def criar(registros: list[Registro]):
    linhas = [[r.data, r.treino, r.exercicio, r.carga] for r in registros]
    planilha.append_rows(linhas)
    return {"recebidos": len(registros)}

app.mount("/", StaticFiles(directory="static", html=True), name="static")
