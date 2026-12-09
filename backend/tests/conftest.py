import pytest


@pytest.fixture(autouse=True)
def _isolar_ambiente(monkeypatch):
    """Testes nunca devem tocar no BACKUP_DIR/RCLONE_REMOTE reais do .env."""
    monkeypatch.setenv("BACKUP_DIR", "")
    monkeypatch.setenv("RCLONE_REMOTE", "")
