#!/usr/bin/env bash
# Start VerdantMol: web app, analysis API and the MD engine (OpenMM).
#
# Ports default to 5273 / 8100 / 8193 so this checkout can run next to the
# older app. Override with WEB_PORT, API_PORT, ENGINE_PORT.
# The MD engine needs its own conda environment (OpenMM, AmberTools). It is
# created in md-engine/.conda-env on first run, or point ENGINE_PYTHON at
# the python of an existing environment.
# Ctrl-C stops everything.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
WEB_PORT="${WEB_PORT:-5273}"
API_PORT="${API_PORT:-8100}"
ENGINE_PORT="${ENGINE_PORT:-8193}"
ENGINE_ENV="$ROOT/md-engine/.conda-env"
ENGINE_PYTHON="${ENGINE_PYTHON:-$ENGINE_ENV/bin/python}"

need() { command -v "$1" >/dev/null 2>&1 || { echo "VerdantMol needs '$1' ($2)." >&2; exit 1; }; }
need uv "https://docs.astral.sh/uv/"
need npm "https://nodejs.org/"

echo "▸ Python packages for the API"
# pkasolver (ligand pKa) is not on PyPI: fetch it once at a pinned commit.
if [ ! -d "$ROOT/server/.vendor/pkasolver" ] && command -v git >/dev/null 2>&1; then
  echo "▸ pkasolver (first run)"
  (cd "$ROOT/server" && sh scripts/fetch_pkasolver.sh) || echo "! pkasolver fetch failed: ligand pKa will be unavailable." >&2
fi
# PyMOL (Viewer selections and alignment) installs from PyPI as the "pymol" extra.
PKA_EXTRA="--extra pymol"
[ -d "$ROOT/server/.vendor/pkasolver" ] && PKA_EXTRA="$PKA_EXTRA --extra pka"
(cd "$ROOT/server" && uv sync --quiet $PKA_EXTRA)

if [ ! -d "$ROOT/web/node_modules" ]; then
  echo "▸ Web packages (first run)"
  (cd "$ROOT/web" && npm install --silent)
fi

start_engine=1
if [ ! -x "$ENGINE_PYTHON" ]; then
  if command -v conda >/dev/null 2>&1; then
    echo "▸ MD engine environment (first run, several minutes)"
    conda env create --quiet -p "$ENGINE_ENV" -f "$ROOT/md-engine/environment.yml"
  else
    echo "! conda not found: MD Setup will be unavailable (the rest works)." >&2
    start_engine=0
  fi
fi

pids=()
cleanup() { kill "${pids[@]}" 2>/dev/null || true; }
trap cleanup EXIT INT TERM

if [ "$start_engine" = 1 ]; then
  (cd "$ROOT/md-engine" && "$ENGINE_PYTHON" -m uvicorn server:app --host 127.0.0.1 --port "$ENGINE_PORT") &
  pids+=($!)
fi

(cd "$ROOT/server" && VERDANTMOL_ENGINE_URL="http://127.0.0.1:$ENGINE_PORT" \
  uv run $PKA_EXTRA uvicorn verdantmol_api.main:app --host 127.0.0.1 --port "$API_PORT") &
pids+=($!)

(cd "$ROOT/web" && VERDANTMOL_API="http://127.0.0.1:$API_PORT" VERDANTMOL_WEB_PORT="$WEB_PORT" npx vite) &
pids+=($!)

echo "▸ VerdantMol: http://localhost:$WEB_PORT"
wait
