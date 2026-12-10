# finbolso

Controle financeiro pessoal que roda no seu computador e é usado pelo celular como app.

| Lançamentos | Agente Ricieri | Comparação |
|---|---|---|
| <img src="prints/lancamentos.png" width="250" alt="Tela de lançamentos do mês"> | <img src="prints/agente.png" width="250" alt="Painel do Agente Ricieri"> | <img src="prints/comparacao.png" width="250" alt="Gráficos de comparação entre meses"> |

*Dados fictícios.*

## O que faz

- Entradas e saídas por mês, com sobra e gráficos de comparação.
- **Agente Ricieri:** atalhos de análise e, com uma chave do Google Gemini (opcional), perguntas livres sobre suas finanças.
- Funciona offline e sincroniza depois.
- Várias contas, com cadastro por convite.
- Backup automático.

**Stack:** FastAPI, SQLite, TypeScript (PWA) e Docker.

## Como rodar

```bash
cp .env.example .env   # em BACKUP_DIR, aponte para uma pasta que já exista
mkdir -p data
docker compose up -d --build
docker compose exec finbolso python scripts/criar_convite.py
```

Abra <http://127.0.0.1:8000> e crie sua conta com o convite.

## Usar no celular

Com o [Tailscale](https://tailscale.com) no computador e no celular:

```bash
tailscale serve --bg 8000
```

Abra no celular o endereço `https://...ts.net` exibido e escolha "Instalar app" (Android) ou "Adicionar à Tela de Início" (iPhone).

## IA e privacidade

Para ativar, preencha `GEMINI_API_KEY` no `.env`. Perguntas digitadas enviam ao Google o texto e um resumo dos meses (categorias e valores), sem identificar você. No plano gratuito, o Google pode usar esse conteúdo.

## Segurança

Feito para rede privada: **não exponha à internet** (não use `tailscale funnel`).

Opcional no Linux, para isolar o container da sua rede local:

```bash
sudo scripts/bloquear-rede-local.sh instalar
```

## Desenvolvimento

```bash
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
(cd frontend && npm ci && npm run build)

# testes
(cd backend && ../.venv/bin/python -m pytest -q)
(cd frontend && npx vitest run)

# app com dados fictícios em http://localhost:8001
.venv/bin/python scripts/seed_exemplo.py
DB_PATH=data/demo.db BACKUP_DIR= .venv/bin/uvicorn app.main:app --app-dir backend --port 8001
```

Login de demonstração: `demo@exemplo.com`, com a senha definida em `scripts/seed_exemplo.py`.

## Licença

[MIT](LICENSE)
