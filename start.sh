#!/usr/bin/env bash
# Start VerdantMol: web app, analysis API and the MD engine (OpenMM).
#
# Ports default to 5273 / 8100 / 8193. Override with WEB_PORT, API_PORT,
# ENGINE_PORT.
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
if [ ! -f "$ROOT/server/.vendor/pkasolver/pyproject.toml" ] && command -v git >/dev/null 2>&1; then
  echo "▸ pkasolver (first run)"
  (cd "$ROOT/server" && sh scripts/fetch_pkasolver.sh) || echo "! pkasolver fetch failed: ligand pKa will be unavailable." >&2
fi
# PyMOL (Viewer selections and alignment) installs from PyPI as the "pymol" extra.
# Versions always come from uv.lock: --locked stops if the lock is out of date.
PKA_EXTRA="--extra pymol"
if [ "$(uname -s)-$(uname -m)" = "Linux-aarch64" ]; then
  # The pinned PyMOL wheel has no Linux ARM64 build: the Viewer then uses its built-in selections.
  PKA_EXTRA=""
  echo "! PyMOL is not available on Linux ARM64: Viewer selections use the built-in language." >&2
fi
if [ -f "$ROOT/server/.vendor/pkasolver/pyproject.toml" ]; then
  PKA_EXTRA="$PKA_EXTRA --extra pka --locked"
else
  # pkasolver is a uv workspace member: without its folder uv cannot re-read
  # the project, so install exactly what uv.lock pins instead.
  PKA_EXTRA="$PKA_EXTRA --frozen"
fi
# The "How can I help?" assistant can use a local AI model. Its runtime
# (llama-cpp-python) is optional and compiled on install, which takes a few
# minutes: VERDANTMOL_ASSISTANT=1 ./start.sh adds it once, later runs keep it.
if [ "${VERDANTMOL_ASSISTANT:-0}" = 1 ] || compgen -G "$ROOT/server/.venv/lib/python*/site-packages/llama_cpp" >/dev/null; then
  [ "${VERDANTMOL_ASSISTANT:-0}" = 1 ] && echo "▸ Local AI runtime for the assistant (first time: a few minutes)"
  PKA_EXTRA="$PKA_EXTRA --extra assistant"
fi
(cd "$ROOT/server" && uv sync --quiet $PKA_EXTRA)

if [ ! -d "$ROOT/web/node_modules" ]; then
  echo "▸ Web packages (first run)"
  # npm ci installs exactly what package-lock.json pins.
  node_major="$(node -p 'process.versions.node.split(".")[0]')"
  [ "$node_major" -ge 22 ] || echo "! Node $(node -v) is older than the tested Node 22+ (web/.nvmrc)." >&2
  (cd "$ROOT/web" && npm ci --silent)
fi

start_engine=1
if [ ! -x "$ENGINE_PYTHON" ]; then
  if command -v conda >/dev/null 2>&1; then
    echo "▸ MD engine environment (first run, several minutes)"
    if [ "$(uname -s)-$(uname -m)" = "Darwin-arm64" ]; then
      # Exact packages and builds from the lock, then any pinned pip packages
      # (the "==" lines of environment.yml; none at present).
      conda create --quiet --yes -p "$ENGINE_ENV" --file "$ROOT/md-engine/conda-osx-arm64.lock"
      pip_pins="$(sed -n 's/^ *- \([A-Za-z0-9_.-]*==[^ ]*\) *$/\1/p' "$ROOT/md-engine/environment.yml")"
      if [ -n "$pip_pins" ]; then
        # shellcheck disable=SC2086
        "$ENGINE_ENV/bin/python" -m pip install --quiet --no-deps $pip_pins
      fi
    else
      # Other platforms solve from the exact versions in environment.yml.
      conda env create --quiet -p "$ENGINE_ENV" -f "$ROOT/md-engine/environment.yml"
    fi
  else
    echo "! conda not found: MD Setup will be unavailable (the rest works)." >&2
    start_engine=0
  fi
fi

# A port still held by an earlier VerdantMol run (left behind when a terminal
# closed) is freed; a port held by any other program stops the start loudly.
free_port() { # port, what, variable to change it
  command -v lsof >/dev/null 2>&1 || return 0
  local pid dir
  for pid in $(lsof -tiTCP:"$1" -sTCP:LISTEN 2>/dev/null || true); do
    dir="$(lsof -a -p "$pid" -d cwd -Fn 2>/dev/null | sed -n 's/^n//p')"
    case "$dir" in
      "$ROOT"/*)
        echo "▸ Stopping a leftover VerdantMol $2 on port $1 (pid $pid)"
        kill "$pid" 2>/dev/null || true ;;
      *)
        echo "VerdantMol cannot start: port $1 ($2) is used by another program (pid $pid)." >&2
        echo "Stop it, or pick another port, e.g. $3=$(( $1 + 10 )) ./start.sh" >&2
        exit 1 ;;
    esac
  done
  for _ in 1 2 3 4 5 6 7 8 9 10; do
    lsof -tiTCP:"$1" -sTCP:LISTEN >/dev/null 2>&1 || return 0
    sleep 0.5
  done
  echo "VerdantMol cannot start: port $1 ($2) is still busy." >&2
  exit 1
}
[ "$start_engine" = 1 ] && free_port "$ENGINE_PORT" "MD engine" ENGINE_PORT
free_port "$API_PORT" "analysis API" API_PORT
free_port "$WEB_PORT" "web app" WEB_PORT

# Stop each server and everything it started (uv and npx run the real server
# as a child, so killing only the subshell would leave it running).
kill_tree() {
  local child
  for child in $(pgrep -P "$1" 2>/dev/null || true); do kill_tree "$child"; done
  kill "$1" 2>/dev/null || true
}
pids=()
cleanup() { for pid in ${pids[@]+"${pids[@]}"}; do kill_tree "$pid"; done; }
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
