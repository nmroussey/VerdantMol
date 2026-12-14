"""Macromolecule page numbers checked against reference values for the trypsin example."""

import json
import subprocess
import sys
from pathlib import Path

from verdantmol_api.config import TRYPSIN_DCD_NAME, TRYPSIN_PDB_NAME
from verdantmol_api.endpoints.how import SCRIPTS
from verdantmol_api.science.macro_info import macro_report, protonation

EX = Path(__file__).resolve().parents[2] / "examples" / "trypsin"
PDB, DCD = str(EX / TRYPSIN_PDB_NAME), str(EX / TRYPSIN_DCD_NAME)


def test_trypsin_macro_report():
    r = macro_report(PDB, DCD, "BEN")
    assert r["n_chains"] == 1 and r["n_frames"] == 1000 and len(r["residues"]) == 224
    # Mass is the true residue-mass sum (23.3 kDa); pI/charge use Stryer pKa values with
    # the 12 disulfide cysteines left out of the titration.
    assert r["summary"] == {"mass_kda": 23.31, "pI": 9.67, "charge_7_4": 5.88, "gravy": -0.06,
                            "rg_mean": 16.46, "rama_outliers_pct": 10.4,
                            "pka_set": r["summary"]["pka_set"]}  # fmt: skip
    assert r["secondary"]["counts"] == {"H": 24, "E": 81, "C": 118}
    assert r["ptms"] == [] and len(r["disulfides"]) == 6
    assert all(1.9 < d["distance"] < 2.2 for d in r["disulfides"])
    assert r["binding_site"] == []  # in frame 0 the ligand is 8.6 Å from the protein (unbound run)


def test_trypsin_protonation():
    rows = {f"{x['residue']}{x['resid']}": x for x in protonation(PDB, DCD)["rows"]}
    assert len(rows) == 39 and not any(x["changes"] for x in rows.values())
    assert (rows["TYR5"]["pka_first"], rows["TYR5"]["pka_last"]) == (10.43, 10.22)
    assert (rows["ASP53"]["pka_first"], rows["ASP53"]["pka_last"]) == (4.57, 3.1)


def test_macro_script_matches_app(tmp_path):
    out = tmp_path / "m.json"
    cmd = [
        sys.executable,
        str(SCRIPTS / "macro.py"),
        "--topology",
        PDB,
        "--trajectory",
        DCD,
        "--ligand",
        "BEN",
    ]
    subprocess.run([*cmd, "--json", str(out)], check=True)
    got = json.loads(out.read_text())
    r = macro_report(PDB, DCD, "BEN")
    assert {k: got[k] for k in r["summary"] if k != "pka_set"} == {
        k: v for k, v in r["summary"].items() if k != "pka_set"
    }
    assert got["disulfides"] == [f"{d['a']}-{d['b']}" for d in r["disulfides"]]
    assert got["dssp"] == r["secondary"]["counts"] and got["binding_site"] == r["binding_site"]
    want = protonation(PDB, DCD)["rows"]
    assert [(x["resid"], x["pka_first"], x["pka_last"]) for x in got["pka"]] == [
        (x["resid"], x["pka_first"], x["pka_last"]) for x in want
    ]


def test_pka_trajectory_and_script(tmp_path):
    from verdantmol_api.science.macro_info import pka_trajectory

    r = pka_trajectory(PDB, DCD, stride=250)
    # 37 = 6 ASP + 4 GLU + 3 HIS (incl. HID/HIE) + 14 LYS + 10 TYR; all 12 CYS are in disulfides.
    assert len(r["residues"]) == 37 and len(r["frames"]) == 4
    assert r["residues"][:2] == ["TYR5", "TYR14"] and r["pka"][0][0] == 10.43
    out = tmp_path / "k.json"
    cmd = [
        sys.executable,
        str(SCRIPTS / "pkatraj.py"),
        "--topology",
        PDB,
        "--trajectory",
        DCD,
        "--stride",
        "250",
    ]
    subprocess.run([*cmd, "--json", str(out)], check=True)
    got = json.loads(out.read_text())
    assert got["residues"] == r["residues"] and got["pka"] == r["pka"]
