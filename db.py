import os
from datetime import date
from sqlalchemy import (create_engine, text, String, Float, Date, Integer,
                        ForeignKey, UniqueConstraint)
from sqlalchemy.orm import (DeclarativeBase, Mapped, mapped_column,
                            relationship, sessionmaker)

URL = os.getenv("DATABASE_URL", "sqlite:///treinos.db")
if URL.startswith(("postgres://", "postgresql://")):
    URL = "postgresql+psycopg2://" + URL.split("://", 1)[1]

engine = create_engine(URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine)

class Base(DeclarativeBase):
    pass

class Exercicio(Base):
    __tablename__ = "exercicios"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nome: Mapped[str] = mapped_column(String(100), unique=True)
    grupo_muscular: Mapped[str | None] = mapped_column(String(50), nullable=True)

class Sessao(Base):
    __tablename__ = "sessoes"
    __table_args__ = (UniqueConstraint("data", "treino"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    data: Mapped[date] = mapped_column(Date, index=True)
    treino: Mapped[str] = mapped_column(String(50))
    observacoes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    series = relationship("Serie", cascade="all, delete-orphan")

class Serie(Base):
    __tablename__ = "series"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sessao_id: Mapped[int] = mapped_column(ForeignKey("sessoes.id", ondelete="CASCADE"), index=True)
    exercicio_id: Mapped[int] = mapped_column(ForeignKey("exercicios.id"), index=True)
    ordem: Mapped[int] = mapped_column(Integer, default=1)
    carga: Mapped[float] = mapped_column(Float)
    repeticoes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rpe: Mapped[float | None] = mapped_column(Float, nullable=True)

VIEW_SQL = """
CREATE VIEW v_series AS
SELECT s.id AS serie_id, se.id AS sessao_id, se.data, se.treino,
       e.nome AS exercicio, e.grupo_muscular, s.ordem, s.carga,
       s.repeticoes, s.rpe,
       s.carga * s.repeticoes AS volume,
       s.carga * (1 + s.repeticoes / 30.0) AS rm_estimado
FROM series s
JOIN sessoes se ON se.id = s.sessao_id
JOIN exercicios e ON e.id = s.exercicio_id
"""

def init_db():
    Base.metadata.create_all(engine)
    with engine.begin() as c:
        c.execute(text("DROP VIEW IF EXISTS v_series"))
        c.execute(text(VIEW_SQL))

init_db()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def registrar(db, data, treino, exercicio, carga, repeticoes=None, rpe=None, grupo=None):
    """Cria exercício/sessão se não existirem e adiciona a série."""
    nome, treino = exercicio.strip(), treino.strip()
    ex = db.query(Exercicio).filter_by(nome=nome).first()
    if not ex:
        ex = Exercicio(nome=nome, grupo_muscular=grupo)
        db.add(ex); db.flush()
    se = db.query(Sessao).filter_by(data=data, treino=treino).first()
    if not se:
        se = Sessao(data=data, treino=treino)
        db.add(se); db.flush()
    ordem = db.query(Serie).filter_by(sessao_id=se.id, exercicio_id=ex.id).count() + 1
    db.add(Serie(sessao_id=se.id, exercicio_id=ex.id, ordem=ordem,
                 carga=carga, repeticoes=repeticoes, rpe=rpe))