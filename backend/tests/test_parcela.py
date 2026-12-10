import sqlite3

from ajuda import entrar
from fastapi.testclient import TestClient

URL = "/api/meses/2026-12/lancamentos"


def test_parcela_salva_avanca_no_mes_novo_e_nao_se_perde(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "teste.db"))
    from app.main import app

    with TestClient(app) as c:
        entrar(c)
        c.post("/api/meses", json={"ano_mes": "2026-12"})
        tv = c.post(URL, json={"categoria": "TV", "saida_centavos": 20000, "parcela": 3}).json()
        c.post(URL, json={"categoria": "Mercado", "saida_centavos": 500})
        assert tv["parcela"] == 3

        # app antigo (sem o campo) edita a linha: a parcela é mantida
        r = c.put(f"{URL}/{tv['id']}", json={"categoria": "TV", "saida_centavos": 25000})
        assert r.json()["parcela"] == 3

        c.post("/api/meses", json={"ano_mes": "2027-01"})
        jan = c.get("/api/meses/2027-01/lancamentos").json()
        assert [l["parcela"] for l in jan] == [4, 0]

        r = c.put(f"{URL}/{tv['id']}", json={"categoria": "TV", "saida_centavos": 25000, "parcela": 0})
        assert r.json()["parcela"] == 0
        assert c.post(URL, json={"categoria": "X", "parcela": 1000}).status_code == 422


def test_banco_existente_ganha_a_coluna_sem_perder_dados(tmp_path, monkeypatch):
    caminho = tmp_path / "teste.db"
    monkeypatch.setenv("DB_PATH", str(caminho))
    from app.db import init_db

    init_db()
    con = sqlite3.connect(caminho)
    con.executescript(
        """ALTER TABLE lancamentos DROP COLUMN parcela;
           ALTER TABLE lancamentos DROP COLUMN parcelas_total;
           ALTER TABLE lancamentos DROP COLUMN valor_total_centavos;
           INSERT INTO usuarios (email, senha_hash, criado_em) VALUES ('a@exemplo.com', 'x', '');
           INSERT INTO meses (usuario_id, ano_mes) VALUES (1, '2026-12');
           INSERT INTO lancamentos (usuario_id, ano_mes, categoria, saida_centavos) VALUES (1, '2026-12', 'Antigo', 777);"""
    )
    con.close()

    init_db()
    init_db()  # rodar de novo não quebra
    con = sqlite3.connect(caminho)
    assert con.execute("SELECT categoria, saida_centavos, parcela FROM lancamentos").fetchall() == [("Antigo", 777, 0)]
    con.close()


def test_total_da_compra_e_copiado_ate_quitar(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "teste.db"))
    from app.main import app

    with TestClient(app) as c:
        entrar(c)
        c.post("/api/meses", json={"ano_mes": "2026-12"})
        c.post(URL, json={"categoria": "TV", "saida_centavos": 10000, "parcela": 2,
                          "parcelas_total": 3, "valor_total_centavos": 30000})
        campos = ("saida_centavos", "parcela", "parcelas_total", "valor_total_centavos")

        c.post("/api/meses", json={"ano_mes": "2027-01"})
        jan = c.get("/api/meses/2027-01/lancamentos").json()[0]
        assert [jan[k] for k in campos] == [10000, 3, 3, 30000]

        # quitada: o mês seguinte mantém a categoria, sem cobrar de novo
        c.post("/api/meses", json={"ano_mes": "2027-02"})
        fev = c.get("/api/meses/2027-02/lancamentos").json()[0]
        assert fev["categoria"] == "TV"
        assert [fev[k] for k in campos] == [0, 0, 0, 0]
