#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .runtime
python3 -m venv .venv
.venv/bin/python -m pip install --disable-pip-version-check --no-input -r requirements.lock
if [[ ! -f .runtime/cpython-3.15.3/.verified ]]; then
    setup_dir=$(mktemp -d .runtime/setup.XXXXXX)
    trap 'rm -rf "$setup_dir"' EXIT
    curl -fsSL --retry 2 -o "$setup_dir/python.zip" \
      https://github.com/brettcannon/cpython-wasi-build/releases/download/v3.15.3/python-3.15.3-wasi_sdk-33.zip
    printf '%s  %s\n' 5c16423350e8ea3fc91d197ba17a3bff79e3ff17e4378c8e47f8f69be277ae09 \
      "$setup_dir/python.zip" | sha256sum --check
    python3 -m zipfile -e "$setup_dir/python.zip" "$setup_dir/cpython"
    touch "$setup_dir/cpython/.verified"
    mv -T "$setup_dir/cpython" .runtime/cpython-3.15.3
fi
if [[ ${1:-} != --server-only ]]; then
    npm --prefix client ci --cache "$PWD/.runtime/npm-cache"
fi
