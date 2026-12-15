"""ProLIF Interaction Map on trypsin (every 25th frame to keep it quick)."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from verdantmol_api.config import TRYPSIN_DCD_NAME, TRYPSIN_PDB_NAME
from verdantmol_api.endpoints.how import SCRIPTS
from verdantmol_api.science.interactions import (
    PROLIF_DOCS,
    PROLIF_VERSION,
    _spread_angles,
    interaction_fingerprint,
)

EX = Path(__file__).resolve().parents[2] / "examples" / "trypsin"
PDB, DCD = str(EX / TRYPSIN_PDB_NAME), str(EX / TRYPSIN_DCD_NAME)


def test_trypsin_interactions_and_script(tmp_path):
    # The ligand is unbound in this run, so its contacts are brief: threshold 0 keeps them all.
    r = interaction_fingerprint(PDB, DCD, ligand="BEN", stride=25, threshold=0.0)
    assert r["n_frames"] == 40 and r["html"] and "<html" in r["html"].lower()
    assert r["rows"][0]["residue"].startswith("ASP53") and r["rows"][0]["frequency"] < 0.1
    out = tmp_path / "p.json"
    # Run it under its download name: a file called prolif.py would shadow the package.
    script = tmp_path / "verdantmol_prolif.py"
    script.write_text((SCRIPTS / "prolif.py").read_text())
    cmd = [
        sys.executable,
        str(script),
        "--topology",
        PDB,
        "--trajectory",
        DCD,
        "--stride",
        "25",
        "--ligand",
        "BEN",
        "--threshold",
        "0",
    ]
    subprocess.run([*cmd, "--json", str(out)], check=True)
    assert json.loads(out.read_text())["rows"] == r["rows"]


def test_job_both_returns_map_and_plot():
    r = interaction_fingerprint(PDB, DCD, ligand="BEN", stride=100, threshold=0.0, job="both", map_png=True)
    assert r["html"] and r["png"] and r["map_png"] and r["map_edges"]
    assert r["prolif_version"] == PROLIF_VERSION
    edge = r["map_edges"][0]
    assert set(edge) == {"residue", "interaction", "ligand_atoms", "frequency", "distance_ang"}
    plot = interaction_fingerprint(PDB, DCD, ligand="BEN", stride=100, threshold=0.0, job="plot")
    assert plot["png"] and plot["html"] is None and plot["map_png"] is None and plot["map_edges"] == []
    assert plot["rows"] == r["rows"]
    with pytest.raises(ValueError, match="job"):
        interaction_fingerprint(PDB, DCD, ligand="BEN", stride=100, job="table")


def test_spread_angles_keeps_order_and_gap():
    import numpy as np

    out = _spread_angles([0.0, 0.05, 0.1, 3.0, 6.25], np.radians(30))
    got = np.sort(np.asarray(out) % (2 * np.pi))
    gaps = np.diff(np.append(got, got[0] + 2 * np.pi))
    assert gaps.min() >= np.radians(30) - 1e-9
    assert abs(np.angle(np.exp(1j * (out[3] - 3.0)))) < 1e-9  # a lone residue stays where its atoms are


def test_prolif_version_is_pinned_everywhere():
    """One ProLIF version in the package pin, the lockfile, the app, the README and the ? script,
    so the linked interaction definitions match the code that runs."""
    import tomllib

    import prolif

    root = Path(__file__).resolve().parents[2]
    deps = tomllib.loads((root / "server" / "pyproject.toml").read_text())["project"]["dependencies"]
    assert f"prolif=={PROLIF_VERSION}" in deps
    lock = (root / "server" / "uv.lock").read_text()
    assert f'name = "prolif"\nversion = "{PROLIF_VERSION}"' in lock
    assert prolif.__version__ == PROLIF_VERSION
    assert f"/en/v{PROLIF_VERSION}/" in PROLIF_DOCS
    web = (root / "web" / "src" / "screens" / "simulation" / "tools" / "prolif.ts").read_text()
    assert f"'{PROLIF_VERSION}'" in web and PROLIF_DOCS in web
    assert f"ProLIF {PROLIF_VERSION}" in (root / "server" / "README.md").read_text()
    assert PROLIF_DOCS in (root / "server" / "README.md").read_text()
    script = (SCRIPTS / "prolif.py").read_text()
    assert f'PROLIF_VERSION = "{PROLIF_VERSION}"' in script and PROLIF_DOCS in script
