#!/usr/bin/env bash
# Recria o hook pre-commit que roda o gitleaks nos arquivos staged.
# (.git/hooks não é versionado pelo Git, então cada clone precisa rodar isto uma vez.)
set -euo pipefail
raiz="$(git rev-parse --show-toplevel)"
hook="$raiz/.git/hooks/pre-commit"
if [ -e "$hook" ]; then
  echo "Já existe $hook; não vou sobrescrever." >&2
  exit 1
fi
cat > "$hook" <<'HOOK'
#!/usr/bin/env bash
# Bloqueia o commit se o gitleaks achar segredos nos arquivos staged.
set -e
if ! command -v gitleaks >/dev/null 2>&1; then
  echo "pre-commit: gitleaks não encontrado; instale-o antes de commitar." >&2
  exit 1
fi
gitleaks git --pre-commit --staged --redact --no-banner
HOOK
chmod +x "$hook"
echo "Hook instalado."
