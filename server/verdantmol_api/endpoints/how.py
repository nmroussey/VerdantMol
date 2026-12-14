""" "How was this data generated?" downloads: one commented, runnable Python
script per analysis tool, kept in `verdantmol_api/how_scripts/<tool>.py`."""

import re
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

router = APIRouter(prefix="/api/how", tags=["how"])
SCRIPTS = Path(__file__).resolve().parents[1] / "how_scripts"


def available() -> list[str]:
    """Tool names that have a script (files starting with '_' are helpers)."""
    return sorted(p.stem for p in SCRIPTS.glob("*.py") if not p.stem.startswith("_"))


@router.get("")
def list_scripts() -> dict:
    """List the tools that offer a downloadable script."""
    return {"tools": available()}


@router.get("/{tool}")
def download_script(tool: str) -> FileResponse:
    # Only plain names that match a real script, so the path cannot leave how_scripts/.
    """Send one tool's script, named verdantmol_<tool>.py."""
    if not re.fullmatch(r"[a-z0-9_]+", tool) or tool not in available():
        raise HTTPException(404, f"No script for '{tool}'.")
    return FileResponse(SCRIPTS / f"{tool}.py", media_type="text/x-python", filename=f"verdantmol_{tool}.py")
