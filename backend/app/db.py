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
    ordem            INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_lanc_mes ON lancamentos(ano_mes, ordem);
"""


def connect() -> sqlite3.Connection:
    caminho = get_settings().db_path
    caminho.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(caminho)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def init_db() -> None:
    conn = connect()
    try:
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()


def get_conn() -> Iterator[sqlite3.Connection]:
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()
