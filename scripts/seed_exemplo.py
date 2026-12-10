#!/usr/bin/env python3
"""Cria um banco de DEMONSTRAÇÃO (data/demo.db) com 2 usuários e 3 meses fictícios.

Nunca toca no banco real: o destino é fixo, e o script não sobrescreve um demo.db existente.

Uso:  .venv/bin/python scripts/seed_exemplo.py
Para ver no app:  DB_PATH=data/demo.db BACKUP_DIR= .venv/bin/uvicorn app.main:app --app-dir backend --port 8001
"""
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DESTINO = RAIZ / "data" / "demo.db"

# definido ANTES de importar o app: o .env não sobrescreve variáveis já presentes
os.environ["DB_PATH"] = str(DESTINO)

sys.path.insert(0, str(RAIZ / "backend"))
from app import auth, repo  # noqa: E402
from app.db import connect, init_db  # noqa: E402

SENHA_DEMO = "demonstracao-ficticia"  # só vale no banco de demonstração

MESES = ["2026-10", "2026-11", "2026-12"]

# categoria: (entradas por mês, saídas por mês), em reais
USUARIOS = {
    "demo@exemplo.com": {
        "Salário": ((5200, 5200, 5200), (0, 0, 0)),
        "Freelance": ((600, 0, 950), (0, 0, 0)),
        "Aluguel": ((0, 0, 0), (1500, 1500, 1500)),
        "Mercado": ((0, 0, 0), (920, 1050, 1180)),
        "Transporte": ((0, 0, 0), (310, 280, 345)),
        "Contas da casa": ((0, 0, 0), (390, 420, 405)),
        "Lazer": ((0, 0, 0), (450, 380, 720)),
        "Saúde": ((0, 0, 0), (180, 260, 180)),
    },
    "ana@exemplo.com": {
        "Salário": ((3800, 3800, 4100), (0, 0, 0)),
        "Aluguel": ((0, 0, 0), (1100, 1100, 1100)),
        "Mercado": ((0, 0, 0), (700, 760, 810)),
        "Estudos": ((0, 0, 0), (350, 350, 350)),
        "Lazer": ((0, 0, 0), (220, 310, 400)),
    },
}


def main() -> int:
    if DESTINO.exists() or DESTINO.is_symlink():
        print("data/demo.db já existe. Apague o arquivo se quiser recriar.")
        return 1
    init_db()
    conn = connect()
    try:
        for email, categorias in USUARIOS.items():
            uid = auth.criar_usuario(conn, email, SENHA_DEMO)
            for i, mes in enumerate(MESES):
                repo.criar_mes(conn, uid, mes)
                # criar_mes copia o mês anterior; aqui cada mês tem valores próprios
                conn.execute("DELETE FROM lancamentos WHERE usuario_id = ? AND ano_mes = ?", (uid, mes))
                for categoria, (entradas, saidas) in categorias.items():
                    if entradas[i] or saidas[i]:
                        repo.criar_lancamento(conn, uid, mes, {
                            "categoria": categoria,
                            "entrada_centavos": entradas[i] * 100,
                            "saida_centavos": saidas[i] * 100,
                        })
    finally:
        conn.close()
    DESTINO.chmod(0o600)
    print(f"Banco de demonstração criado: data/demo.db ({len(USUARIOS)} usuários, {len(MESES)} meses).")
    print("Senha das contas de demonstração: veja SENHA_DEMO neste script.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
