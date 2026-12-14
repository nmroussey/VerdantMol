"""Master summary: run many analyses as one background task, one PDF out.

GET  /api/summary/analyses  -> what can be run (id, label, group)
POST /api/summary/check     -> problems with the settings or output folder
POST /api/tasks/master_summary  starts it (progress is in the task state)
GET  /api/summary/file      -> download the finished PDF
POST /api/summary/reveal    -> show the output folder in Finder / file manager
POST /api/summary/page_pdf  -> PDF of the Macromolecule or Ligand page, same layout
"""

import subprocess
import sys
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

from verdantmol_api.background import POOL
from verdantmol_api.config import OUTPUT_ROOT
from verdantmol_api.summary.catalog import ANALYSES
from verdantmol_api.summary.pages import PageSummaryRequest, build_page_pdf
from verdantmol_api.summary.report import WRITTEN, SummaryRequest, check, default_folder_name, run_summary

router = APIRouter(prefix="/api/summary", tags=["summary"])
POOL.add_tool("master_summary", run_summary, reports_progress=True)


@router.get("/analyses")
def analyses() -> dict:
    """The analyses a summary can include, plus the default output folder and name."""
    return {
        "analyses": [{"id": a.id, "label": a.label, "group": a.group} for a in ANALYSES],
        "default_output_dir": str(OUTPUT_ROOT),
        "default_folder_name": default_folder_name(),
    }


@router.post("/check")
def check_settings(req: SummaryRequest) -> dict:
    """Problems with the chosen analyses or output folder, before anything runs."""
    return check(req)


@router.get("/file")
def download(path: str) -> FileResponse:
    # Only paths this process wrote can be fetched, so this cannot serve other files from disk.
    """Send a summary PDF that this server wrote."""
    if path not in WRITTEN or not Path(path).is_file():
        raise HTTPException(404, "Not a summary file.")
    return FileResponse(path, media_type="application/pdf", filename=Path(path).name)


class RevealBody(BaseModel):
    """Path of a summary file or folder to show."""

    path: str


@router.post("/reveal")
def reveal(body: RevealBody) -> dict:
    """Open a summary folder this server wrote in Finder or the file manager."""
    if body.path not in WRITTEN or not Path(body.path).exists():
        raise HTTPException(404, "Not a summary folder.")
    opener = "open" if sys.platform == "darwin" else "xdg-open"
    try:
        subprocess.Popen([opener, body.path])  # noqa: S603 — path is one this process wrote
    except OSError as e:
        raise HTTPException(500, f"Could not open the folder: {e}") from e
    return {"ok": True}


@router.post("/page_pdf")
def page_pdf(req: PageSummaryRequest) -> Response:
    """PDF of the Macromolecule or Ligand page, sent straight back as a download."""
    try:
        pdf, name = build_page_pdf(req)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except OSError as e:
        raise HTTPException(400, f"Could not read the input files: {e}") from e
    return Response(
        pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}"'}
    )
