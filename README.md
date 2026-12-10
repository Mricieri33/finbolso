# finbolso

Controle financeiro pessoal que roda no seu computador e é usado pelo celular como app.

| Lançamentos | Calculadora | Parcelas |
|---|---|---|
| <img src="prints/lancamentos.png" width="250" alt="Tela de lançamentos do mês"> | <img src="prints/calculadora.png" width="250" alt="Calculadora com a lista de valores somados"> | <img src="prints/parcelas.png" width="250" alt="Compra parcelada com valor pago e restante"> |

| Agente Ricieri | Comparação | Tema escuro |
|---|---|---|
| <img src="prints/agente.png" width="250" alt="Painel do Agente Ricieri"> | <img src="prints/comparacao.png" width="250" alt="Gráficos de comparação entre meses"> | <img src="prints/escuro.png" width="250" alt="Lançamentos no tema escuro"> |

*Dados fictícios.*

## O que faz

- Entradas e saídas por mês, com sobra e gráficos de comparação.
- **Calculadora:** toque em um valor e some um a um; a lista fica salva para editar depois.
- **Parcelas:** informe o total e a quantidade; o app calcula a parcela, o que já foi pago e o que falta, e avança no mês seguinte.
- Arraste as linhas para mudar a ordem.
- **Limpar valores:** zera todas as saídas, entradas ou as duas no mês aberto.
- **Desfazer** a última ação e restaurar linhas em **Excluídos**.
- Meses podem ser renomeados ou excluídos. Um mês excluído volta se for criado de novo.
- **Agente Ricieri:** atalhos de análise e, com uma chave do Google Gemini (opcional), perguntas livres sobre suas finanças.
- Tema claro e escuro.
- Funciona offline e sincroniza depois (mudar ordem, renomear e restaurar precisam de conexão).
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

## Atualização automática (opcional, Linux)

O GitHub Actions roda os testes e o build a cada push. No seu computador, um timer verifica a cada 5 minutos se há commit novo na `main` com o CI aprovado e reconstrói o container. Precisa do [GitHub CLI](https://cli.github.com) autenticado.

```bash
scripts/atualizar.sh instalar   # liga
scripts/atualizar.sh remover    # desliga
journalctl --user -u finbolso-atualizar   # log
```

Quem conseguir dar push na `main` passa a rodar código no seu computador: proteja a conta com autenticação em duas etapas.

## Usar no celular

Com o [Tailscale](https://tailscale.com) no computador e no celular:

```bash
tailscale serve --bg 8000
```

Abra no celular o endereço `https://...ts.net` exibido e escolha "Instalar app" (Android) ou "Adicionar à Tela de Início" (iPhone).

## IA e privacidade

Para ativar, preencha `GEMINI_API_KEY` no `.env`. Perguntas digitadas enviam ao Google o texto e um resumo dos meses (categorias e valores), sem identificar você. No plano gratuito, o Google pode usar esse conteúdo.

## Segurança

Feito para rede privada. O recomendado é **não expor à internet**.

Opcional no Linux, para isolar o container da sua rede local:

```bash
sudo scripts/bloquear-rede-local.sh instalar
```

## Expor na internet (opcional, por sua conta e risco)

Qualquer pessoa com o endereço verá a tela de login. O app não tem redefinição de senha pelo usuário nem registro de acessos, e o limite de tentativas de login zera quando ele reinicia. Antes, use senhas longas e únicas em todas as contas.

Com o Tailscale Funnel, que já entrega HTTPS e não exige abrir porta no roteador:

```bash
tailscale funnel --bg 8000          # ativa e mostra o endereço público
tailscale funnel status             # confere
tailscale funnel --https=443 off    # desativa
```

Não use redirecionamento de porta no roteador nem publique `8000:8000` no `compose.yaml`: o app ficaria em HTTP, com a senha trafegando sem criptografia.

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
