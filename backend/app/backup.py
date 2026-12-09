"""Backup do SQLite com a API nativa (sqlite3.Connection.backup).

Etapa 1: cópia local em BACKUP_DIR. Etapa 2 (opcional): `rclone copy` para RCLONE_REMOTE,
em segundo plano. Nunca copia o .db "no braço" com o app rodando.
Logs não imprimem caminhos nem o conteúdo do .env.
"""
import logging
import os
import re
import shutil
import sqlite3
import subprocess
import threading
from datetime import datetime
from pathlib import Path

from .config import get_settings

log = logging.getLogger("finbolso.backup")

# Só estes nomes são considerados backups (e só eles são rotacionados).
PADRAO = re.compile(r"^finbolso_\d{4}-\d{2}-\d{2}_\d{4}\.db$")


def listar_backups(pasta: Path) -> list[Path]:
    """Backups finbolso_AAAA-MM-DD_HHMM.db da pasta, do mais antigo ao mais novo."""
    try:
        itens = [p for p in pasta.iterdir() if PADRAO.fullmatch(p.name) and p.is_file() and not p.is_symlink()]
    except OSError:
        return []
    return sorted(itens, key=lambda p: p.name)


def copiar_banco(origem: Path, destino: Path) -> None:
    """Cópia consistente via API de backup; confere integridade antes de concluir."""
    tmp = destino.with_name(destino.name + ".tmp")  # não casa com PADRAO
    src = sqlite3.connect(origem)
    dst = sqlite3.connect(tmp)
    try:
        src.backup(dst)
        dst.execute("PRAGMA journal_mode = DELETE")  # arquivo único, sem -wal
        resultado = dst.execute("PRAGMA integrity_check").fetchone()[0]
        if resultado != "ok":
            raise RuntimeError("integrity_check falhou na cópia")
    except Exception:
        dst.close()
        src.close()
        tmp.unlink(missing_ok=True)
        raise
    dst.close()
    src.close()
    os.replace(tmp, destino)


def rotacionar(pasta: Path, manter: int) -> int:
    """Apaga só finbolso_AAAA-MM-DD_HHMM.db dentro de `pasta`, mantendo os `manter` mais novos."""
    manter = max(1, manter)
    removidos = 0
    for arq in listar_backups(pasta)[:-manter]:
        if arq.parent.resolve() != pasta.resolve():
            continue
        arq.unlink(missing_ok=True)
        removidos += 1
    return removidos


class GerenteBackup:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._timer: threading.Timer | None = None
        self._timer_lock = threading.Lock()
        self._threads: list[threading.Thread] = []
        self.nuvem = "desativada"  # desativada | rclone_ausente | executando | ok | erro

    # -- configuração -------------------------------------------------
    def _pasta(self) -> Path | None:
        bruto = get_settings().backup_dir
        return Path(bruto).expanduser() if bruto else None

    def _debounce_s(self) -> float:
        return get_settings().backup_debounce_min * 60

    def _pasta_acessivel(self, pasta: Path) -> bool:
        return pasta.is_dir() and os.access(pasta, os.W_OK)

    # -- execução -----------------------------------------------------
    def fazer_backup(self, agora: datetime | None = None) -> str | None:
        """Backup local + disparo da nuvem. Devolve o nome do arquivo ou None (sem levantar erro)."""
        cfg = get_settings()
        pasta = self._pasta()
        if pasta is None:
            log.warning("BACKUP_DIR vazio: backup desativado")
            return None
        with self._lock:
            try:
                pasta.mkdir(parents=True, exist_ok=True)
                if not self._pasta_acessivel(pasta):
                    raise PermissionError("pasta sem permissão de escrita")
                nome = f"finbolso_{(agora or datetime.now()):%Y-%m-%d_%H%M}.db"
                copiar_banco(cfg.db_path, pasta / nome)
                rotacionar(pasta, cfg.backup_keep)
            except Exception as exc:  # o app nunca cai por causa do backup
                log.warning("backup local falhou: %s", type(exc).__name__)
                return None
        log.info("backup local criado: %s", nome)
        self._disparar_nuvem(pasta)
        return nome

    def _disparar_nuvem(self, pasta: Path) -> None:
        cfg = get_settings()
        remoto = cfg.rclone_remote
        if not remoto:
            self.nuvem = "desativada"
            return
        if remoto.startswith("-") or not shutil.which("rclone"):
            self.nuvem = "rclone_ausente"
            log.warning("etapa de nuvem ignorada: rclone ausente ou RCLONE_REMOTE inválido")
            return
        self.nuvem = "executando"
        t = threading.Thread(target=self._rclone, args=(pasta, remoto, cfg.rclone_timeout_s), daemon=True)
        self._threads.append(t)
        t.start()

    def _rclone(self, pasta: Path, remoto: str, timeout: int) -> None:
        cmd = ["rclone", "copy", str(pasta), remoto, "--include", "finbolso_*.db"]
        try:
            r = subprocess.run(cmd, capture_output=True, timeout=timeout, check=False)
            self.nuvem = "ok" if r.returncode == 0 else "erro"
            if r.returncode != 0:
                log.warning("rclone terminou com código %s", r.returncode)
        except Exception as exc:
            self.nuvem = "erro"
            log.warning("rclone falhou: %s", type(exc).__name__)

    # -- gatilhos -----------------------------------------------------
    def ao_iniciar(self) -> None:
        self.fazer_backup()

    def agendar(self) -> None:
        """Debounce: cada alteração reinicia a contagem."""
        if self._pasta() is None:
            return
        with self._timer_lock:
            if self._timer:
                self._timer.cancel()
            self._timer = threading.Timer(self._debounce_s(), self.fazer_backup)
            self._timer.daemon = True
            self._timer.start()

    def parar(self) -> None:
        with self._timer_lock:
            if self._timer:
                self._timer.cancel()
                self._timer = None

    def aguardar(self) -> None:
        """Espera as threads de nuvem (usado em testes)."""
        for t in list(self._threads):
            t.join()

    # -- status -------------------------------------------------------
    def status(self) -> dict:
        pasta = self._pasta()
        if pasta is None:
            return {"configurado": False, "acessivel": False, "ultimo_backup": None,
                    "quantidade": 0, "nuvem": self.nuvem}
        acessivel = self._pasta_acessivel(pasta)
        arqs = listar_backups(pasta) if acessivel else []
        ultimo = None
        if arqs:
            ultimo = datetime.strptime(arqs[-1].name[9:-3], "%Y-%m-%d_%H%M").isoformat(timespec="minutes")
        return {"configurado": True, "acessivel": acessivel, "ultimo_backup": ultimo,
                "quantidade": len(arqs), "nuvem": self.nuvem}


gerente = GerenteBackup()
