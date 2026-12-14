"""Stability tools: RMSD, RMSF, radius of gyration, COM distance (quick
requests) and SASA (a background task, see endpoints/tasks.py)."""

from collections.abc import Callable

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from verdantmol_api.science import stability

router = APIRouter(prefix="/api/stability", tags=["stability"])


class Trajectory(BaseModel):
    """Fields every stability request shares: the files and the frame stride."""

    pdb_path: str
    dcd_path: str | None = None
    stride: int = Field(1, ge=1)


class RmsdBody(Trajectory):
    """RMSD options: atoms, reference structure, ligand and symmetry correction."""

    selection: str = ""
    reference: str = "pdb"  # pdb | last | frame
    reference_frame: int = 0
    ligand: str = ""
    symmetry: bool = False


class LigandBody(Trajectory):
    """Request with an optional ligand residue name."""

    ligand: str = ""


class ComBody(Trajectory):
    """Two groups (each a kind plus a value) whose centres of mass are compared."""

    a_kind: str = "protein"
    a_value: str = ""
    b_kind: str = "ligand"
    b_value: str = ""
    ligand: str = ""


class SasaBody(Trajectory):
    """SASA options: residues to track, whether to add the ligand, and buried area."""

    resids: list[int] = []
    ligand: str = ""
    include_ligand: bool = False
    buried: bool = False


def guarded(compute: Callable[[], dict]) -> dict:
    """Run a computation and turn input problems into 400 answers with the reason."""
    try:
        return compute()
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except OSError as e:
        raise HTTPException(400, f"Could not read the input files: {e}") from e


def _paths(body: Trajectory) -> tuple[str, str | None]:
    """Topology and trajectory paths, with an empty trajectory treated as none."""
    return body.pdb_path, body.dcd_path or None


@router.post("/rmsd")
def rmsd(body: RmsdBody) -> dict:
    """RMSD per frame against the chosen reference."""
    extra = body.model_dump(exclude={"pdb_path", "dcd_path"})
    return guarded(lambda: stability.rmsd(*_paths(body), **extra))


@router.post("/rmsf")
def rmsf(body: Trajectory) -> dict:
    """RMSF per residue."""
    return guarded(lambda: stability.rmsf(*_paths(body), stride=body.stride))


@router.post("/rg")
def radius_of_gyration(body: LigandBody) -> dict:
    """Radius of gyration per frame, of the protein or the ligand."""
    return guarded(
        lambda: stability.radius_of_gyration(*_paths(body), stride=body.stride, ligand=body.ligand)
    )


@router.post("/com")
def com(body: ComBody) -> dict:
    """Distance between the centres of mass of two groups per frame."""
    extra = body.model_dump(exclude={"pdb_path", "dcd_path"})
    return guarded(lambda: stability.com_distance(*_paths(body), **extra))


def sasa_task(params: dict) -> dict:
    """Background task: SASA per frame for the chosen residues and/or ligand."""
    body = SasaBody(**params)
    if not body.resids and not body.include_ligand and not body.buried:
        raise ValueError("Pick one or more residues, or include the ligand.")
    extra = body.model_dump(exclude={"pdb_path", "dcd_path"})
    return stability.sasa(*_paths(body), **extra)
