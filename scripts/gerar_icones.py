#!/usr/bin/env python3
"""Gera os ícones do PWA: sigla "fb" branca sobre cor sólida. Originais, sem arquivos externos.

Uso: .venv/bin/python scripts/gerar_icones.py
Saída: frontend/public/icons/*.png e frontend/public/favicon.png
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

RAIZ = Path(__file__).resolve().parents[1]
SAIDA = RAIZ / "frontend" / "public"
COR = (15, 118, 110, 255)  # #0f766e
BRANCO = (255, 255, 255, 255)


def _fonte(tamanho: int) -> ImageFont.FreeTypeFont:
    for nome in ("DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf", "Arial Bold.ttf"):
        try:
            return ImageFont.truetype(nome, tamanho)
        except OSError:
            continue
    return ImageFont.load_default(size=tamanho)


def icone(lado: int, *, arredondado: bool, escala_texto: float) -> Image.Image:
    """arredondado=True: cantos transparentes (purpose any). False: sangria total (maskable/iOS)."""
    img = Image.new("RGBA", (lado, lado), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if arredondado:
        d.rounded_rectangle((0, 0, lado - 1, lado - 1), radius=int(lado * 0.22), fill=COR)
    else:
        d.rectangle((0, 0, lado, lado), fill=COR)
    fonte = _fonte(int(lado * escala_texto))
    caixa = d.textbbox((0, 0), "fb", font=fonte)
    x = (lado - (caixa[2] - caixa[0])) / 2 - caixa[0]
    y = (lado - (caixa[3] - caixa[1])) / 2 - caixa[1]
    d.text((x, y), "fb", font=fonte, fill=BRANCO)
    return img


def main() -> None:
    (SAIDA / "icons").mkdir(parents=True, exist_ok=True)
    alvos = {
        SAIDA / "icons" / "icon-192.png": icone(192, arredondado=True, escala_texto=0.52),
        SAIDA / "icons" / "icon-512.png": icone(512, arredondado=True, escala_texto=0.52),
        # maskable: conteúdo dentro da zona segura (círculo de 80%), por isso texto menor
        SAIDA / "icons" / "icon-maskable-512.png": icone(512, arredondado=False, escala_texto=0.38),
        # iOS: 180x180, sem transparência (o iOS arredonda sozinho)
        SAIDA / "icons" / "apple-touch-icon.png": icone(180, arredondado=False, escala_texto=0.46).convert("RGB"),
        SAIDA / "favicon.png": icone(32, arredondado=True, escala_texto=0.6),
    }
    for caminho, img in alvos.items():
        img.save(caminho, optimize=True)
        print(f"gerado {caminho.relative_to(RAIZ)} {img.size}")


if __name__ == "__main__":
    main()
