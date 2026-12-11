#!/bin/sh
# Fetch pkasolver (open-source pKa predictor, MIT) at a pinned commit
# into .vendor/pkasolver, where pyproject.toml's [tool.uv.sources]
# points. It is not on PyPI, and its pyproject names a build backend
# that does not exist ("setuptools.backends.legacy:build"), so the
# checkout is patched to the standard setuptools backend (see the
# other patch below too).
# Run once before `uv sync`:  sh scripts/fetch_pkasolver.sh
set -e
cd "$(dirname "$0")/.."
COMMIT=96db9737e8eb9f9fc9b0a64813467e5a80583642
DEST=.vendor/pkasolver
if [ -d "$DEST/.git" ] && [ "$(git -C "$DEST" rev-parse HEAD)" = "$COMMIT" ]; then
  echo "pkasolver already at $COMMIT"
  exit 0
fi
rm -rf "$DEST"
mkdir -p .vendor
git init -q "$DEST"
git -C "$DEST" remote add origin https://github.com/mayrf/pkasolver
git -C "$DEST" fetch -q --depth 1 origin "$COMMIT"
git -C "$DEST" checkout -q FETCH_HEAD
sed -i.bak 's|setuptools.backends.legacy:build|setuptools.build_meta|' "$DEST/pyproject.toml"
# query.py imports cairosvg at module load only for its reaction-
# drawing helper; that needs the system cairo library. Import it
# lazily so prediction works without cairo installed.
sed -i.bak -e 's|^import cairosvg$||' \
  -e 's|^\( *\)cairosvg.svg2png(|\1import cairosvg\n\1cairosvg.svg2png(|' \
  "$DEST/pkasolver/query.py"
rm -f "$DEST/pyproject.toml.bak" "$DEST/pkasolver/query.py.bak"
# Each ensemble member returns a 1-element array; NumPy 2 refuses
# float() on those, so average over all elements instead.
sed -i.bak -e 's|np.average(consensus_r, axis=0)|np.average(consensus_r)|' \
  -e 's|np.std(consensus_r, axis=0)|np.std(consensus_r)|' "$DEST/pkasolver/query.py"
rm -f "$DEST/pkasolver/query.py.bak"
# Restore the GIN layout the shipped checkpoints were trained with.
python3 scripts/pkasolver_gin_patch.py "$DEST/pkasolver/ml_architecture.py"
echo "pkasolver fetched at $COMMIT"
