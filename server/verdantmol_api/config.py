"""Where VerdantMol reads and writes on this machine.

Everything here can be moved with an environment variable; the defaults
work for a checkout run through start.sh.
"""

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

# Files the tools write (converted trajectories, CatDCD output, MD runs).
OUTPUT_ROOT = Path(os.environ.get("VERDANTMOL_OUTPUTS", str(Path.home() / "VerdantMol_outputs"))).expanduser()
OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)

# Bundled sample systems.
EXAMPLES_DIR = Path(os.environ.get("VERDANTMOL_EXAMPLES", str(REPO_ROOT / "examples")))
TRYPSIN_DIR = EXAMPLES_DIR / "trypsin"
# The bundled example (Zenodo 10.5281/zenodo.8249902): trypsin with benzamidine (BEN), no water.
TRYPSIN_PDB_NAME = "nowat_noCa.pdb"
TRYPSIN_DCD_NAME = "I9R6-NATHAN_bennop-RND5870_4.filtered.dcd"

# Extensions the loaders accept, lower case, without the dot.
TOPOLOGY_EXTENSIONS = frozenset({"pdb", "psf", "prmtop", "parm7", "gro", "mol2", "cif", "pdbx"})
TRAJECTORY_EXTENSIONS = frozenset(
    {"dcd", "xtc", "trr", "nc", "netcdf", "ncdf", "h5", "mdcrd", "crd", "lammpstrj", "xyz", "gro"}
)

# The MD engine (md-engine/, its own conda env with OpenMM and AmberTools)
# answers MD Setup's build/test/run calls. start.sh passes its address;
# an empty value switches MD Setup off.
MD_ENGINE_URL = os.environ.get("VERDANTMOL_ENGINE_URL", "http://127.0.0.1:8193").rstrip("/")
