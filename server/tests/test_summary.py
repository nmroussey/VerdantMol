"""Master summary: settings checks, a full run through the task pool, and
the downloadable teaching script."""

import json
import subprocess
import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient

from verdantmol_api.config import TRYPSIN_DCD_NAME, TRYPSIN_PDB_NAME
from verdantmol_api.endpoints.how import SCRIPTS
from verdantmol_api.main import build_app
from verdantmol_api.science import stability

EX = Path(__file__).resolve().parents[2] / "examples" / "trypsin"
PDB, DCD = str(EX / TRYPSIN_PDB_NAME), str(EX / TRYPSIN_DCD_NAME)


def request(tmp_path, analyses, **extra):
    return {
        "pdb_path": PDB,
        "dcd_path": DCD,
        "stride": 10,
        "ligand": "BEN",
        "analyses": analyses,
        "output_dir": str(tmp_path),
        **extra,
    }


def test_lists_analyses_and_defaults():
    r = TestClient(build_app()).get("/api/summary/analyses").json()
    ids = [a["id"] for a in r["analyses"]]
    assert ids[:2] == ["cluster", "rmsd"] and "prolif" in ids  # alphabetical within each group
    assert r["default_folder_name"].startswith("VerdantMol_summary_")


def test_check_reports_bad_parameters_and_folder(tmp_path):
    client = TestClient(build_app())
    bad = request(
        tmp_path,
        [{"tool": "pkatraj", "params": {"stride": 500}}, {"tool": "phipsi", "params": {"resids": []}}],
        folder_name="a/b",
    )
    r = client.post("/api/summary/check", json=bad).json()
    assert "stride" in r["problems"]["pkatraj"]
    assert r["problems"]["phipsi"] == "Pick one or more residues first."
    assert r["folder_problem"]
    (tmp_path / "taken").mkdir()
    (tmp_path / "taken" / "x.txt").write_text("x")
    r = client.post(
        "/api/summary/check", json=request(tmp_path, [{"tool": "rmsf"}], folder_name="taken")
    ).json()
    assert "already exists" in r["folder_problem"]
    ok = client.post(
        "/api/summary/check", json=request(tmp_path, [{"tool": "rmsf"}], folder_name="fresh")
    ).json()
    assert ok["problems"] == {} and ok["folder_problem"] is None


def test_full_run_keeps_going_after_a_failure(tmp_path):
    client = TestClient(build_app())
    analyses = [
        {"tool": "rmsf"},
        {"tool": "rdf", "params": {"ion_resname": "NA"}},  # trypsin has no ions or water: this one fails
        {"tool": "rg"},
        {"tool": "valence", "params": {"ligand_selection": "resname BEN"}},
    ]
    body = request(tmp_path, analyses, folder_name="run1", save_csv=True, save_png=True)
    task = client.post("/api/tasks/master_summary", json=body).json()["id"]
    for _ in range(300):
        state = client.get(f"/api/tasks/{task}").json()
        if state["state"] in ("succeeded", "failed"):
            break
        time.sleep(0.5)
    assert state["state"] == "succeeded", state
    assert state["progress"]["stage"] == "done"
    res = state["result"]
    assert [i["state"] for i in res["items"]] == ["done", "failed", "done", "done"]
    assert res["n_failed"] == 1 and "NA" in res["items"][1]["error"]
    folder = tmp_path / "run1"
    pdf = folder / "run1.pdf"
    assert pdf.read_bytes()[:5] == b"%PDF-" and res["pages"] >= 5
    assert (folder / "csv" / "01_rmsf" / "rmsf.csv").is_file()
    assert (folder / "png" / "03_rg" / "macro_rg.png").is_file()
    assert not (folder / "csv" / "02_rdf").exists()
    record = json.loads((folder / "parameters.json").read_text())
    assert record["analyses"][1]["state"] == "failed"
    # Shared files carry file names only, never this computer's folders.
    assert record["request"]["pdb_path"] == Path(PDB).name
    assert "output_dir" not in record["request"] and "/" not in record["pdf"]
    assert str(Path.home()) not in (folder / "parameters.json").read_text()
    assert client.get("/api/summary/file", params={"path": str(pdf)}).status_code == 200
    assert client.get("/api/summary/file", params={"path": PDB}).status_code == 404


def test_pdf_only_when_no_extras(tmp_path):
    from verdantmol_api.summary.report import run_summary

    res = run_summary(request(tmp_path, [{"tool": "com"}], folder_name="lean"))
    assert sorted(p.name for p in (tmp_path / "lean").iterdir()) == ["lean.pdf", "parameters.json"]
    assert res["items"][0]["n_charts"] == 1


def test_summary_script_matches_app(tmp_path):
    out = tmp_path / "script_out"
    js = tmp_path / "s.json"
    cmd = [sys.executable, str(SCRIPTS / "summary.py"), "--topology", PDB, "--trajectory", DCD]
    subprocess.run(
        [*cmd, "--out", str(out), "--csv", "--png", "--json", str(js)], check=True, capture_output=True
    )
    got = json.loads(js.read_text())
    want_rmsf = [r["rmsf"] for r in stability.rmsf(PDB, DCD)["residues"]]
    want_rg = stability.radius_of_gyration(PDB, DCD)["macro"]["weighted"]
    assert all(abs(a - b) < 1e-4 for a, b in zip(got["RMSF"]["rmsf"], want_rmsf, strict=True))
    assert all(
        abs(a - b) < 1e-4 for a, b in zip(got["Radius of Gyration"]["rg_weighted"], want_rg, strict=True)
    )
    assert (out / "script_out.pdf").is_file() and (out / "png" / "01_rmsf" / "rmsf_per_residue.png").is_file()


def test_prolif_section_follows_the_chosen_output(tmp_path):
    """Interaction Map in the summary: map, plot or both (the default), in the PDF and the PNG/CSV files."""
    from verdantmol_api.endpoints.tasks import ProlifBody
    from verdantmol_api.summary.figures import render_prolif
    from verdantmol_api.summary.report import SummaryItem, SummaryRequest, build_body, run_summary

    params = {"threshold": 0.0, "stride": 100}
    req = SummaryRequest(**request(tmp_path, [{"tool": "prolif", "params": params}]))
    assert build_body(req, SummaryItem(tool="prolif", params=params)).job == "both"
    res = run_summary(
        request(
            tmp_path, [{"tool": "prolif", "params": params}], folder_name="both", save_csv=True, save_png=True
        )
    )
    assert res["items"][0]["state"] == "done"
    pngs = sorted(p.name for p in (tmp_path / "both" / "png" / "01_prolif").iterdir())
    csvs = sorted(p.name for p in (tmp_path / "both" / "csv" / "01_prolif").iterdir())
    assert pngs == [
        "BEN_interaction_frequency.png",
        "BEN_interaction_map.png",
        "BEN_interaction_plot.png",
    ]
    assert csvs == ["BEN_interaction_map.csv", "BEN_interactions.csv"]
    assert res["items"][0]["n_charts"] == 3

    # The same result, rendered for "map" only and "plot" only.
    from verdantmol_api.summary.catalog import BY_ID

    body = ProlifBody(pdb_path=PDB, dcd_path=DCD, ligand="BEN", stride=100, threshold=0.0, job="both")
    r = BY_ID["prolif"].compute(body)
    only_map = render_prolif(r, body.model_copy(update={"job": "map"}))
    assert [c.name for c in only_map.charts] == ["BEN_interaction_map"]
    assert [t.name for t in only_map.tables] == ["BEN_interaction_map"]
    only_plot = render_prolif(r, body.model_copy(update={"job": "plot"}))
    assert [c.name for c in only_plot.charts] == ["BEN_interaction_frequency", "BEN_interaction_plot"]
    assert [t.name for t in only_plot.tables] == ["BEN_interactions"]
    assert any("ProLIF 2.2.3" in n for n in only_map.notes + only_plot.notes)


def test_prolif_map_only_skips_the_barcode(tmp_path):
    from verdantmol_api.endpoints.tasks import ProlifBody
    from verdantmol_api.summary.catalog import BY_ID

    body = ProlifBody(pdb_path=PDB, dcd_path=DCD, ligand="BEN", stride=100, threshold=0.0, job="map")
    r = BY_ID["prolif"].compute(body)
    assert r["map_png"] and r["png"] is None
    body = body.model_copy(update={"job": "plot"})
    r = BY_ID["prolif"].compute(body)
    assert r["png"] and r["map_png"] is None and r["html"] is None


def test_analyses_are_alphabetical_within_each_group():
    from verdantmol_api.summary.catalog import ANALYSES

    groups = list(dict.fromkeys(a.group for a in ANALYSES))
    assert groups == ["Motion", "Shape", "Torsions", "Contacts", "Chemistry"]
    for g in groups:
        labels = [a.label for a in ANALYSES if a.group == g]
        assert labels == sorted(labels, key=str.casefold), g
