"""ProLIF Interaction Map on trypsin (every 25th frame to keep it quick)."""

import json
import subprocess
import sys
from pathlib import Path

from verdantmol_api.endpoints.how import SCRIPTS
from verdantmol_api.science.interactions import interaction_fingerprint

EX = Path(__file__).resolve().parents[2] / "examples" / "trypsin"
PDB, DCD = str(EX / "nowat_noCa.pdb"), str(EX / "I9R6-NATHAN_bennop-RND5870_4.filtered.dcd")


def test_trypsin_interactions_and_script(tmp_path):
    r = interaction_fingerprint(PDB, DCD, ligand="BEN", stride=25)
    assert r["n_frames"] == 9 and r["html"] and "<html" in r["html"].lower()
    found = {(x["residue"], x["interaction"]) for x in r["rows"]}
    assert ("ASP171.A", "Cationic") in found or ("ASP171", "Cationic") in found
    assert any(res.startswith("CYX197") for res, _ in found)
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
    ]
    subprocess.run([*cmd, "--json", str(out)], check=True)
    assert json.loads(out.read_text())["rows"] == r["rows"]
