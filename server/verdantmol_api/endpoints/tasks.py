"""Background tasks: start a long analysis, then poll it by id.

POST /api/tasks/{tool}   body = the tool's parameters  -> {"id": "..."}
GET  /api/tasks/{id}     -> {"id", "state", "result"? , "error"?}

The worker pool and task records are in verdantmol_api.background.
"""

from collections.abc import Callable
from typing import Literal

from fastapi import APIRouter, Body, HTTPException
from pydantic import Field, ValidationError

from verdantmol_api.background import POOL
from verdantmol_api.endpoints.ion_rdf import IonRdfRequest
from verdantmol_api.endpoints.stability import SasaBody, Trajectory, sasa_task
from verdantmol_api.science.ion_rdf import ion_water_rdf


class ProlifBody(Trajectory):
    """Interaction map options: ligand, frame range, threshold and output kind."""

    ligand: str = "LIG"
    first: int = 0
    last: int | None = None
    threshold: float = Field(0.3, ge=0, le=1)
    job: Literal["map", "plot", "both"] = "map"  # "both" = HTML map and barcode plot


router = APIRouter(prefix="/api/tasks", tags=["tasks"])


def _ion_rdf_task(params: dict) -> dict:
    """Background task: ion-water RDF."""
    req = IonRdfRequest(**params)
    return ion_water_rdf(
        req.pdb_path,
        req.dcd_path,
        req.ion_resname,
        ion_atom=req.ion_atom,
        water_resname=req.water_resname,
        water_atom=req.water_atom,
        stride=max(1, req.stride),
        r_max_ang=req.r_max_ang,
        bin_width_ang=req.bin_width_ang,
    )


def _prolif_task(params: dict) -> dict:
    """Background task: ProLIF interaction fingerprint."""
    from verdantmol_api.science.interactions import interaction_fingerprint

    body = ProlifBody(**params)
    return interaction_fingerprint(
        body.pdb_path,
        body.dcd_path,
        ligand=body.ligand,
        stride=max(1, body.stride),
        first=max(0, body.first),
        last=body.last,
        threshold=body.threshold,
        job=body.job,
    )


class PkaTrajBody(Trajectory):
    """pKa over frames: stride (1-100) and pH (0-14)."""

    stride: int = Field(1, ge=1, le=100)
    ph: float = Field(7.2, ge=0, le=14)


def _pkatraj_task(params: dict) -> dict:
    """Background task: residue pKa values over the trajectory."""
    from verdantmol_api.science.macro_info import pka_trajectory

    body = PkaTrajBody(**params)
    return pka_trajectory(body.pdb_path, body.dcd_path, stride=body.stride, ph=body.ph)


TASKS: dict[str, Callable[[dict], dict]] = {
    "ion_rdf": _ion_rdf_task,
    "sasa": sasa_task,
    "prolif": _prolif_task,
    "pkatraj": _pkatraj_task,
}

for _name, _fn in TASKS.items():
    POOL.add_tool(_name, _fn)


@router.get("")
def available_tasks() -> dict:
    """Names of the tools that run in the background."""
    return {"tools": POOL.tool_names()}


@router.post("/{tool}")
def start_task(tool: str, params: dict = Body(default_factory=dict)) -> dict:
    """Check the parameters, start the tool and return the task id."""
    if tool not in POOL.tool_names():
        raise HTTPException(404, f"No background tool named '{tool}'.")
    schema = {"ion_rdf": IonRdfRequest, "sasa": SasaBody, "prolif": ProlifBody, "pkatraj": PkaTrajBody}.get(
        tool
    )
    # Validate now so a bad request fails at once rather than inside the worker.
    if schema is not None:
        try:
            schema(**params)
        except ValidationError as e:
            raise HTTPException(422, e.errors()) from e
    return {"id": POOL.start(tool, params)}


@router.get("/{task_id}")
def task_state(task_id: str) -> dict:
    """Current state of a task, with its result or error once it ends."""
    state = POOL.snapshot(task_id)
    if state is None:
        raise HTTPException(404, "Unknown task.")
    return state
