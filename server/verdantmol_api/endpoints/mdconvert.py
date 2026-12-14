"""MDConvert: rewrite a trajectory in another format with MDTraj.

Output goes to the outputs folder. Frames are numbered from 1 in the UI,
so `start` and `stop` here are 1-based and inclusive.
"""

import re
from pathlib import Path

import mdtraj as md
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from verdantmol_api.config import OUTPUT_ROOT
from verdantmol_api.systems import LoadError, describe_system

router = APIRouter(prefix="/api/mdconvert", tags=["mdconvert"])

# format id -> (file extension, label shown in the UI)
FORMATS: dict[str, tuple[str, str]] = {
    "dcd": ("dcd", "Binary frames written by NAMD and CHARMM"),
    "xtc": ("xtc", "Small, lossy-precision GROMACS frames"),
    "trr": ("trr", "Full-precision GROMACS frames"),
    "gro": ("gro", "GROMACS text coordinates"),
    "netcdf": ("nc", "NetCDF frames, as written by AMBER"),
    "mdcrd": ("mdcrd", "Plain-text AMBER frames"),
    "hdf5": ("h5", "One HDF5 file holding topology and frames"),
    "pdb": ("pdb", "One MODEL block per frame"),
    "lammpstrj": ("lammpstrj", "Text dump from LAMMPS"),
    "xyz": ("xyz", "Element and x, y, z per atom"),
}


class ConvertBody(BaseModel):
    """Request for one conversion. start/stop are 1-based and inclusive; stride keeps every Nth
    frame.
    """

    topology: str
    trajectory: str | None = None
    format: str = "xtc"
    output_name: str = ""
    stride: int = Field(1, ge=1)
    start: int = Field(1, ge=1)
    stop: int | None = Field(None, ge=1)
    selection: str = ""


def _target(body: ConvertBody, source: Path, ext: str) -> Path:
    """Output path in the outputs folder, built from the requested name or the source file name."""
    stem = body.output_name.strip() or f"{source.stem}_converted"
    # Keep only the file name and safe characters, so the output always lands in OUTPUT_ROOT.
    stem = re.sub(r"[^A-Za-z0-9_.-]+", "_", Path(stem).name)
    if stem.lower().endswith(f".{ext}"):
        stem = stem[: -len(ext) - 1]
    return OUTPUT_ROOT / f"{stem or 'converted'}.{ext}"


@router.get("/formats")
def formats() -> dict:
    """List the output formats with their extensions and descriptions."""
    return {"formats": [{"id": k, "ext": e, "label": lbl} for k, (e, lbl) in FORMATS.items()]}


@router.post("")
def convert(body: ConvertBody) -> dict:
    """Convert the run: frame range and stride first, then the atom selection, then save.

    Answers 400 for a bad frame range, selection or format, and 500 when
    writing the file fails.
    """
    if body.format not in FORMATS:
        raise HTTPException(400, f"Unknown output format '{body.format}'.")
    try:
        info = describe_system(body.topology, body.trajectory)
    except LoadError as e:
        raise HTTPException(400, str(e)) from e
    source = Path(info["trajectory"] or info["topology"])
    traj = md.load(source, top=info["topology"]) if info["trajectory"] else md.load(source)

    stop = body.stop if body.stop is not None else traj.n_frames
    if body.start > traj.n_frames:
        raise HTTPException(400, f"Start frame {body.start} is past the last frame ({traj.n_frames}).")
    if stop < body.start:
        raise HTTPException(400, "The stop frame is before the start frame.")
    # UI frames are 1-based and inclusive; Python slices are 0-based and exclusive.
    traj = traj[body.start - 1 : stop : body.stride]

    if body.selection.strip():
        try:
            atoms = traj.topology.select(body.selection.strip())
        except Exception as e:
            raise HTTPException(400, f"Atom selection not understood: {e}") from e
        if len(atoms) == 0:
            raise HTTPException(400, "The atom selection matches no atoms.")
        traj = traj.atom_slice(atoms)

    ext, _label = FORMATS[body.format]
    out = _target(body, source, ext)
    try:
        traj.save(str(out), force_overwrite=True)
    except Exception as e:
        raise HTTPException(500, f"Writing {out.name} failed: {e}") from e
    return {
        "output_path": str(out),
        "output_name": out.name,
        "n_frames": traj.n_frames,
        "n_atoms": traj.n_atoms,
        "size_mb": round(out.stat().st_size / 1e6, 2),
    }
