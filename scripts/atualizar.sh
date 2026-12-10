#!/usr/bin/env bash
# Atualiza o app sozinho: quando a main do GitHub tem um commit novo e o CI dele passou,
# puxa o código e reconstrói o container.
#
# Uso:  scripts/atualizar.sh instalar   # cria e liga o timer (a cada 5 min)
#       scripts/atualizar.sh remover    # desliga e apaga o timer
#       scripts/atualizar.sh            # verifica e atualiza agora
#
# O timer executa uma CÓPIA deste script, então um push não altera o que roda no host
# até você rodar "instalar" de novo.
set -euo pipefail

copia="$HOME/.local/lib/finbolso/atualizar.sh"
units="$HOME/.config/systemd/user"
estado="$HOME/.local/state/finbolso"
nome=finbolso-atualizar

instalar() {
  local repo
  repo="$(cd "$(dirname "$0")/.." && pwd)"
  mkdir -p "$(dirname "$copia")" "$units"
  install -m 755 "$0" "$copia"
  cat > "$units/$nome.service" <<UNIT
[Unit]
Description=Atualiza o finbolso quando o CI passa

[Service]
Type=oneshot
Environment="FINBOLSO_DIR=$repo"
ExecStart="$copia"
TimeoutStartSec=15min
UNIT
  cat > "$units/$nome.timer" <<UNIT
[Unit]
Description=Verifica atualizações do finbolso a cada 5 minutos

[Timer]
OnBootSec=2min
OnUnitActiveSec=5min

[Install]
WantedBy=timers.target
UNIT
  systemctl --user daemon-reload
  systemctl --user enable --now "$nome.timer"
  echo "Timer ligado. Log: journalctl --user -u $nome"
}

remover() {
  systemctl --user disable --now "$nome.timer" || true
  rm -f "$units/$nome.service" "$units/$nome.timer" "$copia"
  systemctl --user daemon-reload
  echo "Timer removido."
}

atualizar() {
  cd "${FINBOLSO_DIR:-$(dirname "$0")/..}"
  mkdir -p "$estado"
  exec 9>"$estado/atualizar.lock"
  flock -n 9 || return 0

  git fetch --quiet origin main
  local alvo conclusao
  alvo="$(git rev-parse origin/main)"
  [ "$alvo" = "$(cat "$estado/versao" 2>/dev/null || true)" ] && return 0

  # não mexe em trabalho em andamento
  if [ "$(git branch --show-current)" != main ] || [ -n "$(git status --porcelain)" ]; then
    echo "Adiado: o repositório não está na main limpa."
    return 0
  fi
  if ! git merge-base --is-ancestor HEAD "$alvo"; then
    echo "Adiado: há commits locais que não estão no GitHub."
    return 0
  fi

  conclusao="$(gh run list --workflow ci.yml --branch main --event push --commit "$alvo" \
    --limit 1 --json conclusion --jq '.[0].conclusion')"
  if [ "$conclusao" != success ]; then
    echo "Aguardando CI de ${alvo:0:7} (${conclusao:-em andamento})."
    return 0
  fi

  git merge --quiet --ff-only "$alvo"
  docker compose up -d --build --wait --wait-timeout 120
  echo "$alvo" > "$estado/versao"
  echo "Atualizado para ${alvo:0:7}."
}

case "${1:-}" in
  instalar) instalar ;;
  remover) remover ;;
  "") atualizar ;;
  *) echo "Uso: $0 [instalar|remover]" >&2; exit 2 ;;
esac
