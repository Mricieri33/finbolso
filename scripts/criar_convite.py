#!/usr/bin/env python3
"""Gera um convite de uso único para criar uma conta no finbolso.

O código aparece UMA vez, aqui. O banco guarda só o hash. Passe o código à pessoa por um canal privado.

Uso:  .venv/bin/python scripts/criar_convite.py [--dias 7]
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app import auth  # noqa: E402
from app.db import connect, init_db  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dias", type=float, default=7, help="validade em dias (padrão: 7)")
    args = ap.parse_args()
    if args.dias <= 0:
        print("A validade precisa ser maior que zero.")
        return 1
    init_db()
    conn = connect()
    try:
        codigo = auth.criar_convite(conn, args.dias)
    finally:
        conn.close()
    print(f"Convite (vale {args.dias:g} dia(s), uso único):\n\n    {codigo}\n")
    print("Na tela do app: 'Criar conta' -> informe este código, seu e-mail e uma senha.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
