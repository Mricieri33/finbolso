"""Serve o frontend compilado (dist do Vite) na mesma porta da API.

Headers: sw.js sem cache agressivo, manifest com content-type correto,
assets com hash em cache longo. Qualquer rota desconhecida cai no index.html (SPA),
menos /api, que devolve 404 JSON.
"""
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from .config import get_settings

router = APIRouter(include_in_schema=False)

SEM_CACHE = "no-cache"  # sempre revalida (ETag/Last-Modified), nunca serve velho sem perguntar
IMUTAVEL = "public, max-age=31536000, immutable"
TIPOS = {".webmanifest": "application/manifest+json", ".js": "text/javascript"}


def _resposta(arquivo: Path) -> FileResponse:
    cache = IMUTAVEL if arquivo.parent.name == "assets" else SEM_CACHE
    headers = {"Cache-Control": cache, "X-Content-Type-Options": "nosniff"}
    if arquivo.name == "sw.js":
        headers["Service-Worker-Allowed"] = "/"
    return FileResponse(arquivo, media_type=TIPOS.get(arquivo.suffix), headers=headers)


@router.get("/{caminho:path}")
def frontend(caminho: str):
    if caminho == "api" or caminho.startswith("api/"):
        raise HTTPException(404, "Rota da API não encontrada")
    dist = get_settings().frontend_dist.resolve()
    index = dist / "index.html"
    if not index.is_file():
        raise HTTPException(404, "Frontend não compilado (rode: cd frontend && npm run build)")
    alvo = (dist / caminho).resolve()
    if caminho and alvo.is_relative_to(dist) and alvo.is_file():
        return _resposta(alvo)
    return _resposta(index)  # fallback de SPA
