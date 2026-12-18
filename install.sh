#!/usr/bin/env bash
set -euo pipefail
AGKIT_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
AGKIT_PROJECT="${1:-$PWD}"
AGKIT_PROFILE="${2:-standard}"
python3 -c 'import sys; assert sys.version_info >= (3,11), "Python 3.11+ required"'
python3 -m venv "$AGKIT_ROOT/.venv"
"$AGKIT_ROOT/.venv/bin/python" -m pip install --disable-pip-version-check "$AGKIT_ROOT"
"$AGKIT_ROOT/.venv/bin/python" -m agkit --project "$AGKIT_PROJECT" doctor
"$AGKIT_ROOT/.venv/bin/python" -m agkit --project "$AGKIT_PROJECT" install --profile "$AGKIT_PROFILE" --apply
"$AGKIT_ROOT/.venv/bin/python" -m agkit --project "$AGKIT_PROJECT" validate
