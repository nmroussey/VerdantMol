"""POST /api/system/open: validate the Load page's files and describe them."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from verdantmol_api.systems import LoadError, describe_system

router = APIRouter(prefix="/api/system", tags=["system"])


class OpenSystem(BaseModel):
    """Paths the user picked on the Load page; the trajectory is optional."""

    topology: str
    trajectory: str | None = None


@router.post("/open")
def open_system(body: OpenSystem) -> dict:
    """Describe the system, or answer 400 with the reason the files cannot be used."""
    try:
        return describe_system(body.topology, body.trajectory)
    except LoadError as e:
        raise HTTPException(400, str(e)) from e
