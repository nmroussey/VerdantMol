"""HTTP handlers for the Ramachandran plot and the contact map.

The science lives in verdantmol_api.science; these handlers only turn a
JSON body into a call and a ValueError into a 400.
"""

from collections.abc import Callable

import mdtraj as md
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from verdantmol_api.science.contact_frequency import contact_frequency, ligand_names
from verdantmol_api.science.ramachandran import ramachandran

router = APIRouter(prefix="/api/analysis", tags=["structure"])


class TopologyOnly(BaseModel):
    pdb_path: str


class RamaBody(BaseModel):
    pdb_path: str
    dcd_path: str | None = None
    selection: str = "protein"
    first: int | None = None
    last: int | None = None
    stride: int = 1


class ContactBody(BaseModel):
    pdb_path: str
    dcd_path: str | None = None
    mode: str = "macro_macro"
    scheme: str = "heavy"
    cutoff_ang: float = 4.5
    stride: int = 1
    macro_selection: str = ""
    ligand: str = ""
    min_seq_sep: int = 0


def _guarded(compute: Callable[[], dict]) -> dict:
    try:
        return compute()
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except OSError as e:
        raise HTTPException(400, f"Could not read the input files: {e}") from e


@router.post("/ramachandran")
def ramachandran_plot(body: RamaBody) -> dict:
    return _guarded(
        lambda: ramachandran(
            body.pdb_path,
            body.dcd_path,
            selection=body.selection,
            first=body.first,
            last=body.last,
            stride=max(1, body.stride),
        )
    )


@router.post("/contact_frequency")
def contact_map(body: ContactBody) -> dict:
    options = body.model_dump(exclude={"pdb_path", "dcd_path"})
    options["stride"] = max(1, options["stride"])
    return _guarded(lambda: contact_frequency(body.pdb_path, body.dcd_path, **options))


@router.post("/contact_ligands")
def ligands_in_topology(body: TopologyOnly) -> dict:
    """Ligand residue names (non-polymer, non-solvent, 2+ heavy atoms)."""
    return _guarded(lambda: {"ligands": ligand_names(md.load_topology(body.pdb_path))})
