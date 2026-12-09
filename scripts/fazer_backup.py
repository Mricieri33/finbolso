#!/usr/bin/env python3
"""Faz um backup agora (manual). Usa a API de backup do SQLite, então pode rodar com o app ligado.

Uso:  .venv/bin/python scripts/fazer_backup.py
O destino e as demais opções vêm do .env (BACKUP_DIR, BACKUP_KEEP, RCLONE_REMOTE).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.backup import gerente  # noqa: E402


def main() -> int:
    nome = gerente.fazer_backup()
    gerente.aguardar()  # espera o rclone, se estiver configurado
    if nome is None:
        print("Backup não feito: BACKUP_DIR vazio ou pasta inacessível (veja o .env).")
        return 1
    st = gerente.status()
    print(f"Backup criado: {nome}  (total na pasta: {st['quantidade']}; nuvem: {st['nuvem']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
