import sqlite3
import subprocess
import time
from datetime import datetime, timedelta

import pytest
from ajuda import entrar
from fastapi.testclient import TestClient

from app import backup
from app.backup import gerente, listar_backups, rotacionar


@pytest.fixture()
def amb(tmp_path, monkeypatch):
    bdir = tmp_path / "bk"
    monkeypatch.setenv("DB_PATH", str(tmp_path / "t.db"))
    monkeypatch.setenv("BACKUP_DIR", str(bdir))
    monkeypatch.setenv("BACKUP_KEEP", "3")
    monkeypatch.setenv("RCLONE_REMOTE", "")
    yield bdir
    gerente.parar()


def _lancar(c, n=5):
    c.post("/api/meses", json={"ano_mes": "2026-12"})
    for i in range(n):
        c.post("/api/meses/2026-12/lancamentos", json={"categoria": f"C{i}", "saida_centavos": 100 * (i + 1)})


def test_sobe_e_cria_backup_integro(amb):
    from app.main import app

    with TestClient(app) as c:
        entrar(c)
        _lancar(c)
        gerente.fazer_backup(datetime(2030, 1, 1, 10, 0))
        arqs = listar_backups(amb)
        assert arqs
        con = sqlite3.connect(arqs[-1])
        assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert con.execute("SELECT COUNT(*) FROM lancamentos").fetchone()[0] == 5
        con.close()
        st = c.get("/api/backup/status").json()
        assert st["configurado"] and st["acessivel"] and st["quantidade"] >= 1
        assert str(amb) not in str(st)  # sem caminho completo


def test_rotacao_mantem_3_de_5(amb):
    from app.main import app

    with TestClient(app):
        base = datetime(2030, 1, 1, 8, 0)
        for i in range(5):
            gerente.fazer_backup(base + timedelta(minutes=i))
        nomes = [a.name for a in listar_backups(amb)]
        assert nomes == [f"finbolso_2030-01-01_08{m:02d}.db" for m in (2, 3, 4)]


def test_rotacao_nunca_apaga_fora_do_padrao(amb):
    amb.mkdir()
    intactos = ["outro.db", "finbolso_notas.txt", "finbolso_pre-restauracao_2026-01-01_0000.db", "finbolso_x.db"]
    for n in intactos:
        (amb / n).write_text("x")
    for d in range(1, 6):
        (amb / f"finbolso_2026-01-0{d}_0000.db").write_text("x")
    assert rotacionar(amb, 2) == 3
    restantes = {p.name for p in amb.iterdir()}
    assert set(intactos) <= restantes and len(restantes) == len(intactos) + 2


def test_debounce_gera_um_backup_apos_varias_edicoes(amb, monkeypatch):
    from app.main import app

    chamadas = []
    original = gerente.fazer_backup
    monkeypatch.setattr(gerente, "_debounce_s", lambda: 0.6)
    with TestClient(app) as c:
        entrar(c)
        monkeypatch.setattr(gerente, "fazer_backup", lambda *a, **k: (chamadas.append(1), original(*a, **k))[1])
        _lancar(c, 6)  # 7 alterações seguidas
        assert chamadas == []  # ainda dentro da janela
        time.sleep(1.4)
        assert len(chamadas) == 1


def test_backup_dir_vazio_sobe_e_avisa(tmp_path, monkeypatch, caplog):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "t.db"))
    monkeypatch.setenv("BACKUP_DIR", "")
    from app.main import app

    with TestClient(app) as c:
        entrar(c)
        assert c.get("/api/meses").status_code == 200
        assert c.get("/api/backup/status").json()["configurado"] is False
        assert c.post("/api/backup").status_code == 503
    assert "backup desativado" in caplog.text


def test_backup_dir_invalido_sobe_e_avisa(tmp_path, monkeypatch, caplog):
    arquivo = tmp_path / "eh_um_arquivo"
    arquivo.write_text("x")
    monkeypatch.setenv("DB_PATH", str(tmp_path / "t.db"))
    monkeypatch.setenv("BACKUP_DIR", str(arquivo / "sub"))
    from app.main import app

    with TestClient(app) as c:
        entrar(c)
        assert c.get("/api/meses").status_code == 200
        assert c.get("/api/backup/status").json()["acessivel"] is False
    assert "backup local falhou" in caplog.text
    assert str(arquivo) not in caplog.text


def test_rclone_sem_shell_com_timeout(amb, monkeypatch):
    from app.main import app

    monkeypatch.setenv("RCLONE_REMOTE", "meuremote:pasta")
    monkeypatch.setenv("RCLONE_TIMEOUT_S", "7")
    monkeypatch.setattr(backup.shutil, "which", lambda _: "/usr/bin/rclone")
    visto = {}

    def falso(cmd, **kw):
        visto.update(cmd=cmd, kw=kw)
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(backup.subprocess, "run", falso)
    with TestClient(app):
        gerente.fazer_backup(datetime(2030, 1, 1, 9, 0))
        gerente.aguardar()
    assert isinstance(visto["cmd"], list) and visto["cmd"][:2] == ["rclone", "copy"]
    assert "meuremote:pasta" in visto["cmd"]
    assert visto["kw"].get("timeout") == 7 and not visto["kw"].get("shell")
    assert gerente.nuvem == "ok"


def test_rclone_ausente_ou_remote_malicioso_nao_executa(amb, monkeypatch):
    from app.main import app

    chamado = []
    monkeypatch.setattr(backup.subprocess, "run", lambda *a, **k: chamado.append(1))
    monkeypatch.setenv("RCLONE_REMOTE", "--config=/etc/x")
    monkeypatch.setattr(backup.shutil, "which", lambda _: "/usr/bin/rclone")
    with TestClient(app):
        gerente.fazer_backup(datetime(2030, 1, 1, 9, 1))
    assert chamado == [] and gerente.nuvem == "rclone_ausente"
