#!/bin/sh
set -eu
cd "$(dirname "$0")"
# Railpack's Python image doesn't include Node. Keep the toolchain out of the runtime.
tools_dir="$(mktemp -d)"
trap 'rm -rf "$tools_dir" node_modules .next' EXIT
python -m pip install --no-cache-dir --target "$tools_dir" nodejs-wheel==22.20.0
export PYTHONPATH="$tools_dir"
export PATH="$tools_dir/bin:$PATH"
export NEXT_TELEMETRY_DISABLED=1
npm ci --no-audit --no-fund
npm run build
test -s out/index.html
