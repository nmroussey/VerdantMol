"""endpoints/ion_rdf.py — Ion–water radial distribution function endpoints.

  - POST /api/analysis/ion_candidates: ion and water residue types in a topology
  - POST /api/analysis/ion_rdf: per-ion and averaged ion–water g(r)

The RDF also runs as the background job "ion_rdf" (endpoints/tasks.py).
"""

import mdtraj as md
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from verdantmol_api.science.ion_rdf import find_ions, find_waters, ion_water_rdf, known_ion_names

router = APIRouter(prefix="/api")


class IonCandidatesRequest(BaseModel):
    """Request body for POST /api/analysis/ion_candidates."""

    pdb_path: str


class IonRdfRequest(BaseModel):
    """Request body for the ion–water RDF.

    Fields:
        pdb_path: Topology PDB.
        dcd_path: Optional trajectory.
        stride: Keep every Nth frame.
        ion_resname: Ion residue name (from /api/analysis/ion_candidates).
        ion_atom: Ion atom name; empty for every ion atom of those residues.
        water_resname: Water residue name; empty for every water residue.
        water_atom: Water reference atom name; empty for the oxygen.
        r_max_ang: Largest distance in Å.
        bin_width_ang: Histogram bin width in Å.
    """

    pdb_path: str
    dcd_path: str | None = None
    stride: int = 1
    ion_resname: str
    ion_atom: str = ""
    water_resname: str = ""
    water_atom: str = ""
    r_max_ang: float = 10.0
    bin_width_ang: float = 0.05


@router.post("/analysis/ion_candidates")
def run_ion_candidates(req: IonCandidatesRequest):
    """List ion types (with counts), other small residues, water types and
    every recognised ion name."""
    try:
        top = md.load_topology(req.pdb_path)
    except Exception as e:
        raise HTTPException(400, str(e)) from e
    found = find_ions(top)
    return {
        "ions": found["ions"],
        "others": found["others"],
        "waters": find_waters(top),
        "known_names": known_ion_names(),
    }


@router.post("/analysis/ion_rdf")
def run_ion_rdf(req: IonRdfRequest):
    """Ion–water-oxygen g(r) for every ion of one type, with mean and std.

    Raises:
        HTTPException 400: No such ion, no water, or bad parameters.
        HTTPException 500: On unexpected error.
    """
    try:
        return ion_water_rdf(
            req.pdb_path,
            req.dcd_path,
            req.ion_resname,
            ion_atom=req.ion_atom,
            water_resname=req.water_resname,
            water_atom=req.water_atom,
            stride=req.stride,
            r_max_ang=req.r_max_ang,
            bin_width_ang=req.bin_width_ang,
        )
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except Exception as e:
        raise HTTPException(500, str(e)) from e
