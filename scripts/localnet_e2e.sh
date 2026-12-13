#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON_BIN="${ROOT_DIR}/.venv/bin/python"

if [[ ! -x "${PYTHON_BIN}" ]]; then
  echo "Error: ${PYTHON_BIN} not found. Run: uv venv .venv --python 3.12 && uv pip install --python .venv/bin/python -e '.[dev]'" >&2
  exit 1
fi

if ! command -v docker >/dev/null 2>&1 || ! docker info >/dev/null 2>&1; then
  echo "[RTLForge Localnet] Docker daemon is not running."
  echo "Start Docker Desktop (/Applications/Docker.app), then re-run:"
  echo "  ./scripts/localnet_e2e.sh"
  exit 2
fi

exec "${PYTHON_BIN}" "${ROOT_DIR}/scripts/run_localnet_e2e.py" "$@"
