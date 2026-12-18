#!/usr/bin/env bash
set -euo pipefail
AGKIT_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
AGKIT_PROJECT="${1:-$PWD}"
if [[ $# -gt 0 ]]; then shift; fi
"$AGKIT_ROOT/.venv/bin/python" -m pip install --disable-pip-version-check --upgrade "$AGKIT_ROOT"
exec "$AGKIT_ROOT/.venv/bin/python" -m agkit --project "$AGKIT_PROJECT" update "$@"
