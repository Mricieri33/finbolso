# finbolso

Controle financeiro de bolso: lançamentos mensais de entradas e saídas, resumo, comparação entre meses e um chat que ajuda a analisar o orçamento. Feito para rodar no próprio computador e ser usado pelo celular como app (PWA), sem expor nada à internet.

| Lançamentos | Agente Ricieri | Comparação |
|---|---|---|
| <img src="prints/lancamentos.png" width="250" alt="Tela de lançamentos do mês"> | <img src="prints/agente.png" width="250" alt="Painel do Agente Ricieri"> | <img src="prints/comparacao.png" width="250" alt="Gráficos de comparação entre meses"> |

*Dados fictícios, gerados por `scripts/seed_exemplo.py`.*

## Funcionalidades

- Lançamentos por mês; um mês novo começa como cópia do anterior.
- Resumo (entradas, saídas, sobra) e comparação entre meses com gráfico.
- Chat de análise por regras (onde cortar, maior gasto, sobra, comparação).
- Agente de IA opcional (Google Gemini) para perguntas livres: consulta seus meses por conta própria, só leitura, com volta para as regras se não estiver disponível.
- PWA instalável, com fila offline: o que for lançado sem conexão é enviado depois.
- Várias contas com dados isolados; cadastro só por convite de uso único.
- Backup automático do banco.

## Arquitetura

```
celular / navegador
      │ HTTPS (Tailscale, só na rede privada)
      ▼
127.0.0.1:8000 ──► container: FastAPI + frontend compilado
                        │
                        ├─► SQLite (volume data/)
                        ├─► backups (volume BACKUP_DIR)
                        └─► Gemini (opcional)
```

| Parte | Tecnologia |
|---|---|
| Backend | Python 3.12, FastAPI, SQLite |
| Frontend | TypeScript, Vite, Chart.js, service worker |
| Execução | Docker Compose |
| Acesso remoto | Tailscale Serve |
| Testes | pytest, Vitest |

## Como rodar

### Com Docker

```bash
cp .env.example .env       # ajuste BACKUP_DIR para uma pasta existente, fora do repositório
mkdir -p data
docker compose up -d --build
docker compose exec finbolso python scripts/criar_convite.py
```

Abra <http://127.0.0.1:8000>, escolha "Criar conta" e use o convite.

No Linux, o container roda com o usuário 1000: `data/` e a pasta de backup precisam ser graváveis por ele.

### Sem Docker

```bash
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
(cd frontend && npm ci && npm run build)
cp .env.example .env
.venv/bin/uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

### Com dados de demonstração

Cria `data/demo.db` com duas contas fictícias e três meses de lançamentos, sem tocar no banco real (requer a instalação sem Docker):

```bash
.venv/bin/python scripts/seed_exemplo.py
DB_PATH=data/demo.db BACKUP_DIR= .venv/bin/uvicorn app.main:app --app-dir backend --port 8001
```

Abra <http://localhost:8001> e entre com `demo@exemplo.com`. A senha está na constante `SENHA_DEMO` do script.

## Instalar no celular

O PWA precisa de HTTPS. Com o Tailscale instalado no computador e no celular:

```bash
tailscale serve --bg 8000
```

Abra no celular o endereço `https://<maquina>.<sua-tailnet>.ts.net` e:

- **Android (Chrome):** menu > "Instalar app".
- **iPhone (Safari):** compartilhar > "Adicionar à Tela de Início".

Use `serve`, nunca `funnel`: o app não foi feito para ficar aberto na internet.

## Contas e backup

| Tarefa | Comando (com Docker, prefixe com `docker compose exec finbolso`) |
|---|---|
| Gerar convite | `python scripts/criar_convite.py --dias 7` |
| Redefinir senha | `python scripts/redefinir_senha.py pessoa@exemplo.com` |
| Backup manual | `python scripts/fazer_backup.py` |

O backup também roda ao iniciar o app e alguns minutos após cada alteração. Para restaurar, pare o app e use `.venv/bin/python scripts/restaurar_backup.py`, que pede confirmação e guarda uma cópia do banco atual. A cópia para a nuvem via `rclone` só funciona sem Docker (a imagem não inclui o `rclone`).

## Segurança

- Senhas com scrypt; sessões e convites guardados só como hash.
- Cookie `HttpOnly` e `SameSite=Strict`, cabeçalho anti-CSRF, CSP e demais cabeçalhos de segurança.
- Limite de tentativas de login e cadastro por visitante.
- Container somente leitura, sem capabilities, com limites de memória, CPU e processos.
- Porta publicada apenas em `127.0.0.1`; documentação da API desligada.
- Opcional (Linux): impedir o container de alcançar a rede local e o próprio computador:

  ```bash
  sudo scripts/bloquear-rede-local.sh instalar
  ```

## IA e privacidade

A IA só é ativada se houver `GEMINI_API_KEY` no `.env`. Nesse caso, perguntas livres enviam ao Google o texto da pergunta e resumos de meses (categorias e valores): o mês aberto e os que o agente consultar, nunca e-mail ou identificação do usuário. No plano gratuito, o Google pode usar esse conteúdo para melhorar produtos.

## Segredos

Configuração da máquina fica no `.env`, fora do Git; use o `.env.example` como modelo. Banco, backups e `.env` também não entram na imagem Docker. Para barrar segredos em commits, instale o [gitleaks](https://github.com/gitleaks/gitleaks) e rode `scripts/instalar_hooks.sh`.

## Testes

```bash
(cd backend && ../.venv/bin/python -m pytest -q)
(cd frontend && npx vitest run)
```

## Decisões técnicas

- **Valores em centavos (inteiros):** evita erro de arredondamento.
- **SQLite:** poucos usuários, um arquivo só, backup simples pela API nativa.
- **Totais calculados no servidor:** o cliente não é fonte de verdade.
- **Regras antes de IA:** o chat funciona sem chave, sem custo e sem enviar dados para fora.
- **Rede privada em vez de exposição pública:** reduz muito a superfície de ataque.

## Limitações

- Não é seguro para a internet aberta: não há redefinição de senha pelo usuário nem registro de acessos.
- Limites de login e a cota da IA ficam em memória e zeram ao reiniciar.
- O computador precisa estar ligado para o app responder.

## Próximos passos

- Lembrete no dia 1 de cada mês.
- Persistir os limites de tentativas.

## Licença

[MIT](LICENSE)
