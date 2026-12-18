#!/usr/bin/env bash
# Sans argument, ouvre le menu. Avec des arguments, lance directement EMOSEP.
set -eu
cd -- "$(dirname -- "$0")"
python_bin=python
if [[ -x .venv/bin/python ]]; then
    python_bin=.venv/bin/python
elif [[ -x "$HOME/conda/envs/PSYPY_TEMPLATE/bin/python" ]]; then
    python_bin="$HOME/conda/envs/PSYPY_TEMPLATE/bin/python"
fi

if (( $# )); then
    set -- --task emosep "$@"
fi
exec "$python_bin" main.py "$@"
