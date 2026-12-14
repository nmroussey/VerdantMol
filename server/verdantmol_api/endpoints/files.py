"""Read-only view of the local disk for the file pickers.

The browser never uploads anything: the web app asks for a folder listing,
the user picks a file, and the path itself is what the tools receive.
"""

from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from verdantmol_api.config import EXAMPLES_DIR, OUTPUT_ROOT, TRYPSIN_DIR

router = APIRouter(prefix="/api/files", tags=["files"])


def _places() -> list[dict]:
    """Quick-access folders that exist on this machine, as id, label and path."""
    home = Path.home()
    spots = [
        ("home", "Home", home),
        ("desktop", "Desktop", home / "Desktop"),
        ("documents", "Documents", home / "Documents"),
        ("samples", "Sample data", EXAMPLES_DIR),
        ("trypsin", "Trypsin example", TRYPSIN_DIR),
    ]
    return [{"id": key, "label": label, "path": str(p)} for key, label, p in spots if p.is_dir()]


@router.get("/places")
def list_places() -> dict:
    """Quick-access folders shown as chips above the listing."""
    return {"places": _places(), "outputs": str(OUTPUT_ROOT)}


def _describe(entry: Path) -> dict | None:
    """One listing entry, or None when the entry cannot be read (e.g. a broken link)."""
    try:
        is_dir = entry.is_dir()
        size = None if is_dir else entry.stat().st_size
    except OSError:
        return None
    return {
        "name": entry.name,
        "path": str(entry),
        "is_dir": is_dir,
        "ext": "" if is_dir else entry.suffix.lower().lstrip("."),
        "size": size,
    }


@router.get("/list")
def list_folder(path: str = "") -> dict:
    """Folders first, then files, alphabetically; hidden entries are skipped."""
    folder = Path(path).expanduser() if path else Path.home()
    folder = folder.resolve()
    if not folder.is_dir():
        raise HTTPException(404, f"Folder not found: {folder}")
    try:
        children = [c for c in folder.iterdir() if not c.name.startswith(".")]
    except PermissionError as e:
        raise HTTPException(403, f"No permission to read {folder}") from e
    described = [d for d in map(_describe, children) if d is not None]
    described.sort(key=lambda d: (not d["is_dir"], d["name"].lower()))
    parent = str(folder.parent) if folder.parent != folder else None
    return {"path": str(folder), "parent": parent, "entries": described}


@router.get("/output")
def fetch_output(path: str):
    """Download a file the tools wrote. Only files under the outputs folder."""
    target = Path(path).expanduser().resolve()
    root = OUTPUT_ROOT.resolve()
    # resolve() above removes '..' and symlinks, so this check keeps downloads inside the outputs
    # folder.
    if root not in target.parents or not target.is_file():
        raise HTTPException(404, "Not an output file.")
    return FileResponse(target, filename=target.name)
