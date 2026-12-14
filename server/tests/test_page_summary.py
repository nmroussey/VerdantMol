"""PDF summaries of the Macromolecule and Ligand pages (summary/pages.py)."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from verdantmol_api.config import TRYPSIN_DCD_NAME, TRYPSIN_PDB_NAME
from verdantmol_api.main import build_app
from verdantmol_api.summary import pages

EX = Path(__file__).resolve().parents[2] / "examples" / "trypsin"
PDB, DCD = str(EX / TRYPSIN_PDB_NAME), str(EX / TRYPSIN_DCD_NAME)
client = TestClient(build_app())


@pytest.fixture
def captured(monkeypatch):
    """Record what goes into the shared PDF writer, then write it as usual."""
    seen: dict = {}
    real = pages.write_document

    def spy(target, title, fields, items, outputs, settings, when, meta_title, unit="analyses"):
        seen.update(title=title, fields=dict(fields), items=items, outputs=outputs, unit=unit)
        return real(target, title, fields, items, outputs, settings, when, meta_title, unit)

    monkeypatch.setattr(pages, "write_document", spy)
    return seen


def test_macro_pdf_has_every_block(captured):
    req = pages.PageSummaryRequest(page="macro", pdb_path=PDB, dcd_path=DCD, ligand="BEN", ph=7.2)
    pdf, name = pages.build_page_pdf(req)
    assert pdf.startswith(b"%PDF") and name.startswith("VerdantMol_macromolecule_") and name.endswith(".pdf")
    labels = [i["label"] for i in captured["items"]]
    assert labels == [
        "Sequence and shape",
        "Key numbers",
        "Links and ligand contacts",
        "Protonation",
        "Residue table",
    ]
    assert all(i["state"] == "done" for i in captured["items"])
    assert captured["title"] == "Macromolecule summary" and captured["unit"] == "sections"
    # The same numbers the page shows (see test_macro_info).
    notes = " ".join(captured["outputs"][1].notes)
    assert "23.31 kDa" in notes and "pI 9.67" in notes
    # 224 residues -> six table figures of at most 40 rows.
    assert len(captured["outputs"][-1].charts) == 6


def test_cover_shows_file_names_date_and_version_only(captured):
    req = pages.PageSummaryRequest(page="ligand", pdb_path=PDB, dcd_path=DCD, ligand="BEN", stride=50)
    pages.build_page_pdf(req)
    f = captured["fields"]
    assert f["Topology"] == TRYPSIN_PDB_NAME and f["Trajectory"] == TRYPSIN_DCD_NAME
    assert f["App version"] == f"VerdantMol {pages.app_version()}" and pages.app_version() != "unknown"
    assert not any(str(Path.home()) in str(v) for v in f.values())


def test_ligand_pdf_blocks_and_rmsd_stride(captured):
    req = pages.PageSummaryRequest(page="ligand", pdb_path=PDB, dcd_path=DCD, ligand="BEN", stride=50)
    pages.build_page_pdf(req)
    labels = [i["label"] for i in captured["items"]]
    assert labels[:4] == ["Structure", "Properties", "Rule checks", "Ring skeleton"]
    assert labels[-1] == "Movement during the run"
    rmsd = captured["outputs"][-1].tables[0].rows
    assert len(rmsd) == 1 + 20  # header + 1000 frames / stride 50
    assert any("NC(=[NH2+])c1ccccc1" in n for n in captured["outputs"][0].notes)


def test_without_trajectory_there_is_no_rmsd_block(captured):
    req = pages.PageSummaryRequest(page="ligand", pdb_path=PDB, ligand="BEN")
    pages.build_page_pdf(req)
    assert "Movement during the run" not in [i["label"] for i in captured["items"]]
    assert captured["fields"]["Trajectory"] == "none (topology frames only)"


def test_a_failing_block_is_reported_and_the_rest_kept(captured, monkeypatch):
    import verdantmol_api.science.ligand_info as li

    def broken(*_a, **_k):
        raise ValueError("pkasolver is not installed")

    monkeypatch.setattr(li, "ligand_pka", broken)
    pages.build_page_pdf(pages.PageSummaryRequest(page="ligand", pdb_path=PDB, ligand="BEN"))
    by_label = {i["label"]: i for i in captured["items"]}
    assert by_label["Protonation (pKa)"]["state"] == "failed"
    assert "pkasolver is not installed" in by_label["Protonation (pKa)"]["error"]
    assert by_label["Properties"]["state"] == "done"


def test_endpoint_downloads_a_pdf():
    r = client.post("/api/summary/page_pdf", json={"page": "macro", "pdb_path": PDB, "ligand": "BEN"})
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert 'filename="VerdantMol_macromolecule_' in r.headers["content-disposition"]
    assert r.content.startswith(b"%PDF")


def test_endpoint_refuses_a_missing_ligand():
    none = client.post("/api/summary/page_pdf", json={"page": "ligand", "pdb_path": PDB, "ligand": ""})
    assert none.status_code == 400 and "no ligand" in none.json()["detail"]
    wrong = client.post("/api/summary/page_pdf", json={"page": "ligand", "pdb_path": PDB, "ligand": "XYZ"})
    assert wrong.status_code == 400 and "XYZ" in wrong.json()["detail"]
