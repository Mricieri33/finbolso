"""Aplicação FastAPI. Uvicorn deve escutar apenas em 127.0.0.1."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import get_settings
from .db import init_db
from .routes import router


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="finbolso", lifespan=lifespan)

# CORS só para o Vite em localhost (modo dev)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[get_settings().dev_origin],
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type"],
)
app.include_router(router)
