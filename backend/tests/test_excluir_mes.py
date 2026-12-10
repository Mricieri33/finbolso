from ajuda import entrar
from fastapi.testclient import TestClient


def test_excluir_mes_e_recuperar(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "teste.db"))
    from app.main import app

    with TestClient(app) as c, TestClient(app) as outra:
        entrar(c)
        c.post("/api/meses", json={"ano_mes": "2026-11"})
        c.post("/api/meses/2026-11/lancamentos", json={"categoria": "A", "saida_centavos": 100})
        c.post("/api/meses/2026-11/lancamentos", json={"categoria": "B", "saida_centavos": 200})
        c.post("/api/meses", json={"ano_mes": "2026-12"})

        entrar(outra, "b@exemplo.com")
        assert outra.delete("/api/meses/2026-11").status_code == 404

        assert c.delete("/api/meses/2026-11").status_code == 204
        assert [m["ano_mes"] for m in c.get("/api/meses").json()] == ["2026-12"]
        assert c.get("/api/meses/2026-12").json()["copiado_de"] is None
        assert len(c.get("/api/meses/2026-12/lancamentos").json()) == 2  # o outro mês não muda
        assert c.get("/api/meses-excluidos").json() == ["2026-11"]
        assert outra.get("/api/meses-excluidos").json() == []

        # recriar traz as linhas de volta, sem copiar nem duplicar
        assert c.post("/api/meses", json={"ano_mes": "2026-11"}).status_code == 201
        linhas = c.get("/api/meses/2026-11/lancamentos").json()
        assert [(l["categoria"], l["saida_centavos"]) for l in linhas] == [("A", 100), ("B", 200)]
        assert c.get("/api/meses-excluidos").json() == []
        assert c.get("/api/meses/2026-11/excluidos").json() == []
