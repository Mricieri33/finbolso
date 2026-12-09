import pytest


@pytest.fixture(autouse=True)
def _isolar_ambiente(monkeypatch):
    """Testes nunca devem tocar no BACKUP_DIR/RCLONE_REMOTE reais do .env."""
    monkeypatch.setenv("BACKUP_DIR", "")
    monkeypatch.setenv("RCLONE_REMOTE", "")
    monkeypatch.setenv("GEMINI_API_KEY", "")  # testes nunca falam com o Google nem usam a chave real


@pytest.fixture(autouse=True)
def _zerar_limites():
    from app import auth

    from app import ia

    auth.zerar_limites()
    ia.zerar_cota()
    yield
    auth.zerar_limites()
    ia.zerar_cota()
