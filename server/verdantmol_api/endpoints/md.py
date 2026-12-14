"""MD Setup (OpenMM simulation preparation).

Thin proxy to the bundled engine's /md/* endpoints (md-engine/), which hold OpenMM,
openmmforcefields and AmberTools. Run folders live under
<outputs>/md/<name>; this router picks that path so the engine never
writes elsewhere, and zips a folder for download.
"""

import io
import re
import zipfile
from pathlib import Path

import httpx
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from verdantmol_api.config import MD_ENGINE_URL, OUTPUT_ROOT

router = APIRouter(prefix="/api/md")

MD_ROOT = OUTPUT_ROOT / "md"


class BuildRequest(BaseModel):
    """POST /api/md/build: inputs, run name and settings."""

    receptor_pdb: str
    ligand_sdf: str | None = None
    name: str
    options: dict = {}


class FolderRequest(BaseModel):
    """A run by name, with optional dry-run steps or platform."""

    name: str
    steps: int = 1000
    platform: str | None = None


def _folder(name: str) -> Path:
    """Run folder for a name, cleaned to safe characters, under the MD outputs folder."""
    clean = re.sub(r"[^A-Za-z0-9_.-]+", "_", name.strip()).strip("._")
    if not clean:
        raise HTTPException(400, "Give the run a name.")
    return MD_ROOT / clean


def _engine(path: str, body: dict, timeout: float = 600) -> dict:
    """POST to the MD engine and return its JSON answer.

    Engine errors come back with the engine's status code and message;
    a missing or unreachable engine gives 503.
    """
    if not MD_ENGINE_URL:
        raise HTTPException(503, "The MD engine is not configured (VERDANTMOL_ENGINE_URL).")
    try:
        r = httpx.post(f"{MD_ENGINE_URL}{path}", json=body, timeout=timeout)
    except httpx.HTTPError as e:
        raise HTTPException(503, f"The MD engine is not reachable: {e}") from e
    if r.status_code >= 400:
        # The engine is a FastAPI app too: pass on its 'detail' message when there is one.
        detail = (
            r.json().get("detail", r.text)
            if r.headers.get("content-type", "").startswith("application/json")
            else r.text
        )
        raise HTTPException(r.status_code, detail)
    return r.json()


@router.post("/build")
def md_build(req: BuildRequest):
    """Build (or rebuild) the run folder for this name."""
    folder = _folder(req.name)
    return {
        "name": folder.name,
        **_engine(
            "/md/build",
            {
                "receptor_pdb": req.receptor_pdb,
                "ligand_sdf": req.ligand_sdf or None,
                "out_dir": str(folder),
                "options": req.options,
            },
            timeout=1800,
        ),
    }


@router.post("/test")
def md_test(req: FolderRequest):
    """Short minimisation + MD timing on this machine."""
    return _engine("/md/test", {"out_dir": str(_folder(req.name)), "steps": req.steps}, timeout=1800)


@router.post("/run")
def md_run(req: FolderRequest):
    """Start the simulation in the background."""
    return _engine("/md/run", {"out_dir": str(_folder(req.name)), "platform": req.platform})


@router.post("/stop")
def md_stop(req: FolderRequest):
    """Stop a running simulation."""
    return _engine("/md/stop", {"out_dir": str(_folder(req.name))})


@router.post("/status")
def md_status(req: FolderRequest):
    """Progress of a run, plus the paths to open it in Simulation Analysis."""
    folder = _folder(req.name)
    st = _engine("/md/status", {"out_dir": str(folder)}, timeout=30)
    return {
        **st,
        "folder": str(folder),
        "pdb_path": str(folder / "system.pdb"),
        "dcd_path": str(folder / "production.dcd") if st.get("has_trajectory") else None,
    }


@router.get("/download")
def md_download(name: str):
    """Zip the run folder (without trajectory and checkpoint) to run elsewhere."""
    folder = _folder(name)
    if not (folder / "md_config.json").exists():
        raise HTTPException(404, "Build the system first.")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(folder.iterdir()):
            if f.is_file() and f.suffix not in (".dcd", ".chk", ".pid") and f.name != "stage_done.txt":
                z.write(f, f"{folder.name}/{f.name}")
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{folder.name}.zip"'},
    )
