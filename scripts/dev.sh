#!/usr/bin/env bash
# Executa o Arch Reference no Bazzite sem tocar no sistema-base.
# Cria um venv em ~/.local/share/arch-reference (ou usa o .venv do projeto).
set -euo pipefail

cd "$(dirname "$0")/.."

PYTHON="${PYTHON:-python3}"
if ! command -v "$PYTHON" >/dev/null 2>&1; then
    echo "python3 não encontrado. No Bazzite, instale via Distrobox ou use um container." >&2
    exit 1
fi

if [ ! -d .venv ]; then
    echo "Criando ambiente virtual em .venv …"
    "$PYTHON" -m venv .venv
fi

. .venv/bin/activate
python -m pip install -q --upgrade pip
python -m pip install -q -e '.[gui]'

exec arch-reference-gui "$@"
