"""Stability tools: RMSD, RMSF, radius of gyration, COM distance (quick
requests) and SASA (a background task, see endpoints/tasks.py)."""

from collections.abc import Callable

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from verdantmol_api.science import stability

router = APIRouter(prefix="/api/stability", tags=["stability"])


class Trajectory(BaseModel):
    pdb_path: str
    dcd_path: str | None = None
    stride: int = Field(1, ge=1)


class RmsdBody(Trajectory):
    selection: str = ""
    reference: str = "pdb"  # pdb | last | frame
    reference_frame: int = 0
    ligand: str = ""
    symmetry: bool = False


class LigandBody(Trajectory):
    ligand: str = ""


class ComBody(Trajectory):
    a_kind: str = "protein"
    a_value: str = ""
    b_kind: str = "ligand"
    b_value: str = ""
    ligand: str = ""


class SasaBody(Trajectory):
    resids: list[int] = []
    ligand: str = ""
    include_ligand: bool = False
    buried: bool = False


def guarded(compute: Callable[[], dict]) -> dict:
    try:
        return compute()
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except OSError as e:
        raise HTTPException(400, f"Could not read the input files: {e}") from e


def _paths(body: Trajectory) -> tuple[str, str | None]:
    return body.pdb_path, body.dcd_path or None


@router.post("/rmsd")
def rmsd(body: RmsdBody) -> dict:
    extra = body.model_dump(exclude={"pdb_path", "dcd_path"})
    return guarded(lambda: stability.rmsd(*_paths(body), **extra))


@router.post("/rmsf")
def rmsf(body: Trajectory) -> dict:
    return guarded(lambda: stability.rmsf(*_paths(body), stride=body.stride))


@router.post("/rg")
def radius_of_gyration(body: LigandBody) -> dict:
    return guarded(
        lambda: stability.radius_of_gyration(*_paths(body), stride=body.stride, ligand=body.ligand)
    )


@router.post("/com")
def com(body: ComBody) -> dict:
    extra = body.model_dump(exclude={"pdb_path", "dcd_path"})
    return guarded(lambda: stability.com_distance(*_paths(body), **extra))


def sasa_task(params: dict) -> dict:
    body = SasaBody(**params)
    if not body.resids and not body.include_ligand and not body.buried:
        raise ValueError("Enter at least one residue number, or include the ligand.")
    extra = body.model_dump(exclude={"pdb_path", "dcd_path"})
    return stability.sasa(*_paths(body), **extra)
