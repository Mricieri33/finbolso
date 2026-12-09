"""Aplicação FastAPI. Uvicorn deve escutar apenas em 127.0.0.1."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import events
from .backup import gerente
from .config import get_settings
from .db import init_db
from .routes import router, router_auth
from .estatico import router as router_estatico


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    gerente.ao_iniciar()
    yield
    gerente.parar()


_log = logging.getLogger("finbolso")
if not _log.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(levelname)s:     %(name)s: %(message)s"))
    _log.addHandler(_h)
_log.setLevel(logging.INFO)
_log.propagate = False

app = FastAPI(title="finbolso", lifespan=lifespan)

# CORS só para o Vite em localhost (modo dev)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[get_settings().dev_origin],
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type", "X-Finbolso"],
)
events.ao_alterar(gerente.agendar)
app.include_router(router_auth)
app.include_router(router)
app.include_router(router_estatico)  # catch-all: sempre por último
