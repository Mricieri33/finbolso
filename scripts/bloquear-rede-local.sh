#!/usr/bin/env bash
# Impede o container finbolso de abrir conexões para este computador, a rede
# de casa ou uma VPN. A internet continua acessível. Só a rede desse container
# (interface finbolso0) é afetada. Precisa de root.
# Uso: sudo bloquear-rede-local.sh [aplicar|instalar|remover]
set -euo pipefail

BRIDGE=finbolso0
CHAIN=FINBOLSO
INSTALLED=/usr/local/sbin/finbolso-firewall
UNIT=/etc/systemd/system/finbolso-firewall.service
PRIVATE_RANGES="10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 100.64.0.0/10 169.254.0.0/16"
HOST_RULE=(-i "$BRIDGE" -m conntrack --ctstate NEW -j DROP)

[ "$(id -u)" -eq 0 ] || { echo "Execute com sudo." >&2; exit 1; }

apply() {
  iptables -N "$CHAIN" 2>/dev/null || iptables -F "$CHAIN"
  iptables -A "$CHAIN" -m conntrack --ctstate ESTABLISHED,RELATED -j RETURN
  for range in $PRIVATE_RANGES; do
    iptables -A "$CHAIN" -d "$range" -j DROP
  done
  iptables -C DOCKER-USER -i "$BRIDGE" -j "$CHAIN" 2>/dev/null ||
    iptables -I DOCKER-USER -i "$BRIDGE" -j "$CHAIN"
  iptables -C INPUT "${HOST_RULE[@]}" 2>/dev/null || iptables -I INPUT "${HOST_RULE[@]}"
  echo "Bloqueio aplicado."
}

install_service() {
  # o root executa uma cópia própria, nunca um script que o usuário comum possa editar
  install -o root -g root -m 755 "$0" "$INSTALLED"
  cat >"$UNIT" <<UNITFILE
[Unit]
Description=Firewall do container finbolso
After=docker.service
Requires=docker.service
PartOf=docker.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=$INSTALLED aplicar

[Install]
WantedBy=multi-user.target docker.service
UNITFILE
  systemctl daemon-reload
  systemctl enable finbolso-firewall.service
  systemctl restart finbolso-firewall.service
  echo "Bloqueio instalado: volta sozinho após reiniciar."
}

remove() {
  systemctl disable --now finbolso-firewall.service 2>/dev/null || true
  rm -f "$UNIT" "$INSTALLED"
  systemctl daemon-reload
  iptables -D DOCKER-USER -i "$BRIDGE" -j "$CHAIN" 2>/dev/null || true
  iptables -D INPUT "${HOST_RULE[@]}" 2>/dev/null || true
  iptables -F "$CHAIN" 2>/dev/null || true
  iptables -X "$CHAIN" 2>/dev/null || true
  echo "Bloqueio removido."
}

case "${1:-aplicar}" in
  aplicar) apply ;;
  instalar) install_service ;;
  remover) remove ;;
  *) echo "use: aplicar, instalar ou remover" >&2; exit 1 ;;
esac
