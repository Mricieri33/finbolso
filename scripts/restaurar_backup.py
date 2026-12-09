#!/usr/bin/env python3
"""Restaura um backup do finbolso.

Fluxo: lista os backups -> você escolhe -> salva o banco atual como
finbolso_pre-restauracao_AAAA-MM-DD_HHMM.db -> só então restaura.
Exige o app PARADO. Pede confirmação digitada antes de sobrescrever.

Uso:  .venv/bin/python scripts/restaurar_backup.py
      .venv/bin/python scripts/restaurar_backup.py --db /outro/banco.db   (ex.: cópia de teste)
"""
import argparse
import socket
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.backup import copiar_banco, listar_backups  # noqa: E402
from app.config import get_settings  # noqa: E402


def app_rodando(porta: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", porta)) == 0


def main() -> int:
    cfg = get_settings()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", type=Path, help="banco de destino (padrão: DB_PATH do .env)")
    ap.add_argument("--backup-dir", type=Path, help="pasta de backups (padrão: BACKUP_DIR do .env)")
    ap.add_argument("--indice", type=int, help="número do backup (pula a pergunta de escolha)")
    ap.add_argument("--sim", action="store_true", help="pula a confirmação digitada (use só em cópias de teste)")
    args = ap.parse_args()

    destino = args.db or cfg.db_path
    pasta = args.backup_dir or (Path(cfg.backup_dir).expanduser() if cfg.backup_dir else None)
    if pasta is None or not pasta.is_dir():
        print("BACKUP_DIR não configurado ou inacessível.")
        return 1
    if args.db is None and app_rodando(cfg.port):
        print(f"O app parece estar rodando na porta {cfg.port}. Pare-o antes de restaurar.")
        return 1

    backups = listar_backups(pasta)
    if not backups:
        print("Nenhum backup encontrado.")
        return 1
    print("Backups disponíveis (mais novo por último):")
    for i, b in enumerate(backups, 1):
        print(f"  {i:2d}) {b.name}  ({b.stat().st_size // 1024} KB)")

    escolha = args.indice if args.indice else int(input("Número do backup a restaurar: ") or 0)
    if not 1 <= escolha <= len(backups):
        print("Escolha inválida.")
        return 1
    alvo = backups[escolha - 1]

    print(f"\nVai SUBSTITUIR o banco {destino.name} pelo conteúdo de {alvo.name}.")
    if not args.sim and input("Digite RESTAURAR para continuar: ").strip() != "RESTAURAR":
        print("Cancelado.")
        return 1

    if destino.exists():
        pre = pasta / f"finbolso_pre-restauracao_{datetime.now():%Y-%m-%d_%H%M}.db"
        copiar_banco(destino, pre)
        print(f"Banco atual salvo em {pre.name}")

    destino.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(f"file:{alvo}?mode=ro", uri=True)
    dst = sqlite3.connect(destino)
    try:
        src.backup(dst)
        ok = dst.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        src.close()
        dst.close()
    print(f"Restaurado. integrity_check: {ok}")
    return 0 if ok == "ok" else 2


if __name__ == "__main__":
    sys.exit(main())
