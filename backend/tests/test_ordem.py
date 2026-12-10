from ajuda import entrar
from fastapi.testclient import TestClient

URL = "/api/meses/2026-12/lancamentos"


def test_reordenar_linhas(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "teste.db"))
    from app.main import app

    with TestClient(app) as c, TestClient(app) as outra:
        entrar(c)
        c.post("/api/meses", json={"ano_mes": "2026-12"})
        a, b, d = [c.post(URL, json={"categoria": n}).json()["id"] for n in "ABD"]

        assert c.put("/api/meses/2026-12/ordem", json={"ids": [d, a, b]}).status_code == 204
        assert [l["categoria"] for l in c.get(URL).json()] == ["D", "A", "B"]

        # lista incompleta ou repetida não muda nada
        for ids in ([a, b], [a, a, b], [a, b, d, 999]):
            assert c.put("/api/meses/2026-12/ordem", json={"ids": ids}).status_code == 409
        assert [l["categoria"] for l in c.get(URL).json()] == ["D", "A", "B"]

        # outra conta não reordena as linhas desta
        entrar(outra, "b@exemplo.com")
        outra.post("/api/meses", json={"ano_mes": "2026-12"})
        assert outra.put("/api/meses/2026-12/ordem", json={"ids": [a, b, d]}).status_code == 409
