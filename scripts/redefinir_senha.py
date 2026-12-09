#!/usr/bin/env python3
"""Redefine a senha de uma conta (não há e-mail de recuperação). Encerra todos os logins dela.

Uso:  .venv/bin/python scripts/redefinir_senha.py pessoa@exemplo.com
A nova senha é pedida no terminal (não aparece na tela nem fica no histórico).
"""
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app import auth  # noqa: E402
from app.db import connect, init_db  # noqa: E402


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 1
    email = sys.argv[1].strip().lower()
    init_db()
    conn = connect()
    try:
        row = conn.execute("SELECT id FROM usuarios WHERE email = ?", (email,)).fetchone()
        if not row:
            print("Conta não encontrada.")
            return 1
        senha = getpass.getpass("Nova senha: ")
        if senha != getpass.getpass("Repita a nova senha: "):
            print("As senhas não conferem.")
            return 1
        if erro := auth.validar_senha(senha, email):
            print(erro)
            return 1
        auth.definir_senha(conn, row["id"], senha)
    finally:
        conn.close()
    print("Senha redefinida. Todos os logins dessa conta foram encerrados.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
