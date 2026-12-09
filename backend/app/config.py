"""Configuração lida de variáveis de ambiente (.env fora do Git)."""
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


def _int(nome: str, padrao: int) -> int:
    try:
        return int(os.environ.get(nome, "") or padrao)
    except ValueError:
        return padrao


def _caminho(nome: str, padrao: str) -> Path:
    p = Path(os.environ.get(nome) or padrao)
    return p if p.is_absolute() else ROOT / p


@dataclass(frozen=True)
class Settings:
    port: int
    db_path: Path
    backup_dir: str
    backup_keep: int
    backup_debounce_min: int
    rclone_remote: str
    rclone_timeout_s: int
    dev_origin: str
    frontend_dist: Path
    sessao_dias: int
    gemini_api_key: str
    gemini_model: str
    ia_timeout_s: int
    ia_limite_dia: int
    ia_limite_global_dia: int


def get_settings() -> Settings:
    """Lido a cada chamada, para os testes poderem trocar o ambiente."""
    db = Path(os.environ.get("DB_PATH") or "data/finbolso.db")
    if not db.is_absolute():
        db = ROOT / db
    return Settings(
        port=_int("PORT", 8000),
        db_path=db,
        backup_dir=os.environ.get("BACKUP_DIR", "").strip(),
        backup_keep=_int("BACKUP_KEEP", 30),
        backup_debounce_min=_int("BACKUP_DEBOUNCE_MIN", 5),
        rclone_remote=os.environ.get("RCLONE_REMOTE", "").strip(),
        rclone_timeout_s=_int("RCLONE_TIMEOUT_S", 120),
        dev_origin=os.environ.get("DEV_ORIGIN", "http://localhost:5173"),
        frontend_dist=_caminho("FRONTEND_DIST", "frontend/dist"),
        sessao_dias=_int("SESSAO_DIAS", 30),
        gemini_api_key=os.environ.get("GEMINI_API_KEY", "").strip(),
        gemini_model=os.environ.get("GEMINI_MODEL", "").strip() or "gemini-3.5-flash-lite",
        ia_timeout_s=_int("IA_TIMEOUT_S", 20),
        ia_limite_dia=_int("IA_LIMITE_DIA", 30),
        ia_limite_global_dia=_int("IA_LIMITE_GLOBAL_DIA", 200),
    )
