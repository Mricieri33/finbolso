import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "icons").mkdir()
    (dist / "index.html").write_text("<html>app</html>")
    (dist / "sw.js").write_text("// sw")
    (dist / "manifest.webmanifest").write_text("{}")
    (dist / "assets" / "index-abc123.js").write_text("console.log(1)")
    (dist / "icons" / "icon-192.png").write_bytes(b"\x89PNG")
    (tmp_path / "segredo.txt").write_text("nao-deve-vazar")
    monkeypatch.setenv("FRONTEND_DIST", str(dist))
    monkeypatch.setenv("DB_PATH", str(tmp_path / "t.db"))
    monkeypatch.setenv("BACKUP_DIR", "")
    from app.main import app

    with TestClient(app) as c:
        yield c


def test_index_e_fallback_spa(client):
    for caminho in ("/", "/qualquer/rota"):
        r = client.get(caminho)
        assert r.status_code == 200 and "app" in r.text and r.headers["cache-control"] == "no-cache"


def test_service_worker_sem_cache_agressivo(client):
    r = client.get("/sw.js")
    assert r.headers["cache-control"] == "no-cache"
    assert r.headers["service-worker-allowed"] == "/"
    assert "javascript" in r.headers["content-type"]


def test_manifest_content_type(client):
    assert client.get("/manifest.webmanifest").headers["content-type"].startswith("application/manifest+json")


def test_assets_com_hash_em_cache_longo(client):
    r = client.get("/assets/index-abc123.js")
    assert "immutable" in r.headers["cache-control"] and "max-age=31536000" in r.headers["cache-control"]


def test_icone_png(client):
    r = client.get("/icons/icon-192.png")
    assert r.headers["content-type"] == "image/png"


def test_api_desconhecida_e_404_json_nao_html(client):
    r = client.get("/api/nao-existe")
    assert r.status_code == 404 and r.headers["content-type"].startswith("application/json")
    assert client.get("/api/meses").status_code == 401  # a API real continua valendo (exige login)


def test_nao_sai_da_pasta_dist(client):
    for tentativa in ("/../segredo.txt", "/%2e%2e/segredo.txt", "/..%2fsegredo.txt"):
        assert "nao-deve-vazar" not in client.get(tentativa).text


def test_sem_build_devolve_404_claro(tmp_path, monkeypatch):
    monkeypatch.setenv("FRONTEND_DIST", str(tmp_path / "vazio"))
    monkeypatch.setenv("DB_PATH", str(tmp_path / "t.db"))
    monkeypatch.setenv("BACKUP_DIR", "")
    from app.main import app

    with TestClient(app) as c:
        assert c.get("/").status_code == 404
        assert c.get("/api/meses").status_code == 401
