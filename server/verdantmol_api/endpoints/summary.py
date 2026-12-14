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
    return {
        "analyses": [{"id": a.id, "label": a.label, "group": a.group} for a in ANALYSES],
        "default_output_dir": str(OUTPUT_ROOT),
        "default_folder_name": default_folder_name(),
    }


@router.post("/check")
def check_settings(req: SummaryRequest) -> dict:
    return check(req)


@router.get("/file")
def download(path: str) -> FileResponse:
    if path not in WRITTEN or not Path(path).is_file():
        raise HTTPException(404, "Not a summary file.")
    return FileResponse(path, media_type="application/pdf", filename=Path(path).name)


class RevealBody(BaseModel):
    path: str


@router.post("/reveal")
def reveal(body: RevealBody) -> dict:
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
    try:
        pdf, name = build_page_pdf(req)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except OSError as e:
        raise HTTPException(400, f"Could not read the input files: {e}") from e
    return Response(
        pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}"'}
    )
