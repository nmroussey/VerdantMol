"""Watson-Crick tool on a hand-built G·C pair (no nucleic example is bundled yet)."""

import mdtraj as md
import numpy as np

from verdantmol_api.science import nucleic


def gc_pair(tmp_path):
    top = md.Topology()
    chain = top.add_chain()
    g, c = top.add_residue("DG", chain, 1), top.add_residue("DC", chain, 2)
    el = md.element.get_by_symbol
    # Flat bases in z = 0; donor/acceptor pairs 2.9 Å apart along x.
    g_atoms = {
        "O6": (0, 2.2, 0),
        "N1": (0, 0, 0),
        "N2": (0, -2.2, 0),
        "C2": (-1, -1, 0),
        "N3": (-2, -1.5, 0),
        "C4": (-2.5, 0, 0),
        "C5": (-2, 1.2, 0),
        "C6": (-1, 1.3, 0),
        "C1'": (-3.5, -2.5, 0),
        "P": (-6, -5, 1),
    }
    c_atoms = {
        "N4": (2.9, 2.2, 0),
        "N3": (2.9, 0, 0),
        "O2": (2.9, -2.2, 0),
        "N1": (4, -1, 0),
        "C2": (3.8, -1.2, 0),
        "C4": (3.9, 1.2, 0),
        "C5": (5, 1, 0),
        "C6": (5.2, -0.2, 0),
        "C1'": (6.4, -2.5, 0),
        "P": (9, -5, -1),
    }
    xyz = []
    for res, atoms in ((g, g_atoms), (c, c_atoms)):
        for name, pos in atoms.items():
            top.add_atom(name, el(name[0]), res)
            xyz.append(pos)
    path = tmp_path / "gc.pdb"
    md.Trajectory(np.array([xyz]) / 10.0, top).save(str(path))
    return str(path)


def test_pair_detection_and_hbonds(tmp_path):
    pdb = gc_pair(tmp_path)
    assert nucleic.suggest_pairs(pdb) == [[0, 1]]
    out = nucleic.watson_crick(pdb, None, pairs=[[1, 0]])  # order does not matter
    pair = out["pairs"][0]
    assert pair["label"] == "DG1–DC2" and pair["canonical"]
    assert [h["name"] for h in pair["hbonds"]] == ["O6–N4", "N1–N3", "N2–O2"]
    assert all(abs(h["mean"] - 2.9) < 1e-2 for h in pair["hbonds"])
    assert pair["geometry"]["plane_angle"][0] < 1.0
    assert out["grooves"] == []  # grooves need at least three pairs


def test_wc_script_matches_app(tmp_path):
    import json
    import subprocess
    import sys

    from verdantmol_api.endpoints.how import SCRIPTS

    pdb = gc_pair(tmp_path)
    out = tmp_path / "wc.json"
    subprocess.run(
        [sys.executable, str(SCRIPTS / "wc.py"), "--topology", pdb, "--auto-pairs", "--json", str(out)],
        check=True,
    )
    got = json.loads(out.read_text())["pairs"][0]
    want = nucleic.watson_crick(pdb, None, pairs=[[0, 1]])["pairs"][0]
    assert [round(v[0], 3) for v in got["hbonds"].values()] == [h["values"][0] for h in want["hbonds"]]
    assert abs(got["plane_angle"][0] - want["geometry"]["plane_angle"][0]) < 1e-2


DNA = str(__import__("pathlib").Path(__file__).resolve().parents[2] / "examples" / "dna" / "1BNA.pdb")


def test_dickerson_dodecamer():
    pairs = nucleic.suggest_pairs(DNA)
    assert len(pairs) == 12
    out = nucleic.watson_crick(DNA, None, pairs=pairs)
    for p in out["pairs"]:
        assert all(2.5 < h["mean"] < 3.4 for h in p["hbonds"])
        assert 10.0 < p["geometry"]["c1_c1"][0] < 11.0
    majors = [g["major"][0] for g in out["grooves"] if g["major"]]
    minors = [g["minor"][0] for g in out["grooves"] if g["minor"]]
    assert all(10 < m < 13.5 for m in majors)  # B-DNA major groove ~11.7 Å
    assert min(minors) < 4.5  # narrow minor groove at the central AATT


def test_wc_script_grooves_match_app(tmp_path):
    import json
    import subprocess
    import sys

    from verdantmol_api.endpoints.how import SCRIPTS

    out = tmp_path / "wc.json"
    subprocess.run(
        [sys.executable, str(SCRIPTS / "wc.py"), "--topology", DNA, "--auto-pairs", "--json", str(out)],
        check=True,
    )
    got = json.loads(out.read_text())["grooves"]
    want = nucleic.watson_crick(DNA, None, pairs=nucleic.suggest_pairs(DNA))["grooves"]
    for g, w in zip(got, want, strict=True):
        for side in ("minor", "major"):
            assert (g[side] is None) == (w[side] is None)
            if g[side]:
                assert abs(g[side][0] - w[side][0]) < 1e-3
