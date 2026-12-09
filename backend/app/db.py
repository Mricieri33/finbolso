"""SQLite: conexão por requisição e criação do esquema."""
import sqlite3
from collections.abc import Iterator

from .config import get_settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS meses (
    ano_mes    TEXT PRIMARY KEY
               CHECK (ano_mes GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]'),
    criado_em  TEXT NOT NULL DEFAULT (datetime('now')),
    copiado_de TEXT
);
CREATE TABLE IF NOT EXISTS lancamentos (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    ano_mes          TEXT NOT NULL REFERENCES meses(ano_mes) ON DELETE CASCADE,
    categoria        TEXT NOT NULL CHECK (length(trim(categoria)) > 0),
    saida_centavos   INTEGER NOT NULL DEFAULT 0 CHECK (saida_centavos >= 0),
    entrada_centavos INTEGER NOT NULL DEFAULT 0 CHECK (entrada_centavos >= 0),
    ordem            INTEGER NOT NULL DEFAULT 0,
    chave_cliente    TEXT
);
CREATE INDEX IF NOT EXISTS idx_lanc_mes ON lancamentos(ano_mes, ordem);
"""


def connect() -> sqlite3.Connection:
    caminho = get_settings().db_path
    caminho.parent.mkdir(parents=True, exist_ok=True)
    # check_same_thread=False: o FastAPI abre e fecha a conexão em threads diferentes do pool;
    # cada conexão serve uma única requisição por vez, então é seguro.
    conn = sqlite3.connect(caminho, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def init_db() -> None:
    conn = connect()
    try:
        conn.executescript(SCHEMA)
        # Migração: bancos criados antes da fila offline não têm chave_cliente.
        colunas = {r["name"] for r in conn.execute("PRAGMA table_info(lancamentos)")}
        if "chave_cliente" not in colunas:
            conn.execute("ALTER TABLE lancamentos ADD COLUMN chave_cliente TEXT")
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_lanc_chave ON lancamentos(chave_cliente) "
            "WHERE chave_cliente IS NOT NULL"
        )
        conn.commit()
    finally:
        conn.close()


def get_conn() -> Iterator[sqlite3.Connection]:
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()
