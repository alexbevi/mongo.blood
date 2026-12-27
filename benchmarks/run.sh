#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")"
if [[ ${1:-} == --build ]]; then
    bash build.sh
    shift
fi
cd node
source "$HOME/.nvm/nvm.sh"
nvm use
cd ..
exec .venv/bin/python run.py "$@"
