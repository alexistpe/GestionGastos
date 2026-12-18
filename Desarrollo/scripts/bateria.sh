#!/usr/bin/env bash
set -euo pipefail

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

PYTHON="$RAIZ/.venv/bin/python"
if [ ! -x "$PYTHON" ]; then
    PYTHON="$(command -v python3 || command -v python || true)"
fi
if [ -z "${PYTHON:-}" ]; then
    echo "No se encontró Python." >&2
    exit 1
fi

exec "$PYTHON" "$RAIZ/scripts/bateria.py" "$@"
