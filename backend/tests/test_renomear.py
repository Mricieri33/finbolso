from ajuda import entrar
from fastapi.testclient import TestClient


def test_renomear_mes(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "teste.db"))
    from app.main import app

    with TestClient(app) as c, TestClient(app) as outra:
        entrar(c)
        c.post("/api/meses", json={"ano_mes": "2026-11"})
        c.post("/api/meses/2026-11/lancamentos", json={"categoria": "Luz", "saida_centavos": 100})
        c.post("/api/meses", json={"ano_mes": "2026-12"})

        r = c.put("/api/meses/2026-11", json={"ano_mes": "2025-03"})
        assert r.status_code == 200 and r.json()["ano_mes"] == "2025-03"
        assert [m["ano_mes"] for m in c.get("/api/meses").json()] == ["2025-03", "2026-12"]
        assert c.get("/api/meses/2025-03/lancamentos").json()[0]["categoria"] == "Luz"
        assert c.get("/api/meses/2026-12").json()["copiado_de"] == "2025-03"
        assert c.get("/api/meses/2026-11").status_code == 404

        # não sobrescreve um mês que já existe
        assert c.put("/api/meses/2025-03", json={"ano_mes": "2026-12"}).status_code == 409
        assert len(c.get("/api/meses/2026-12/lancamentos").json()) == 1
        assert c.put("/api/meses/2025-03", json={"ano_mes": "2025-13"}).status_code == 422

        # outra conta não renomeia o mês desta
        entrar(outra, "b@exemplo.com")
        assert outra.put("/api/meses/2025-03", json={"ano_mes": "2024-01"}).status_code == 404
