"""Structure endpoints: secondary structure, backbone and side-chain angles,
clustering, native contacts, angle/dihedral series, valence checks, ligand
and macromolecule reports, and protonation states.

The heavier science modules are imported inside their handlers so the
server starts quickly; each is loaded the first time its tool is used.
"""

from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from verdantmol_api.config import OUTPUT_ROOT
from verdantmol_api.endpoints.stability import Trajectory, guarded
from verdantmol_api.science import clustering, structure

router = APIRouter(prefix="/api/structure", tags=["structure"])


@router.post("/dssp")
def dssp(body: Trajectory) -> dict:
    """Secondary structure (DSSP) per residue and frame."""
    return guarded(lambda: structure.dssp(body.pdb_path, body.dcd_path or None, stride=body.stride))


class ResidueBody(Trajectory):
    """Request limited to some residues (resids); empty means all."""

    resids: list[int] = []


class ChiBody(ResidueBody):
    """Side-chain angle request: which chi angles (1-4) to compute."""

    which: list[int] = [1]


@router.post("/phipsi")
def phipsi(body: ResidueBody) -> dict:
    """Backbone phi/psi angles per frame for the chosen residues."""
    return guarded(
        lambda: structure.phi_psi(
            body.pdb_path, body.dcd_path or None, resids=body.resids, stride=body.stride
        )
    )


@router.post("/chi")
def chi(body: ChiBody) -> dict:
    """Side-chain chi angles per frame for the chosen residues."""
    return guarded(
        lambda: structure.chi_angles(
            body.pdb_path, body.dcd_path or None, resids=body.resids, which=body.which, stride=body.stride
        )
    )


class ClusterBody(Trajectory):
    """Clustering options: number of clusters, method, alignment and the atoms used."""

    n_clusters: int = 5
    method: str = "kmeans"
    align: bool = True
    on: str = "alignment"
    ligand: str = ""
    resids: list[int] = []


class ExportBody(Trajectory):
    """Frames to write out, and the format (pdb or dcd) and file name."""

    frames: list[int]
    fmt: str = "pdb"
    name: str = "cluster"


@router.post("/cluster")
def cluster(body: ClusterBody) -> dict:
    """Group the trajectory frames into clusters (needs a trajectory)."""
    if not body.dcd_path:
        raise HTTPException(400, "Clustering needs a trajectory.")
    extra = body.model_dump(exclude={"pdb_path", "dcd_path"})
    return guarded(lambda: clustering.cluster(body.pdb_path, body.dcd_path, **extra))


@router.post("/cluster/export")
def cluster_export(body: ExportBody) -> FileResponse:
    """Write the chosen frames to the outputs folder and send the file."""
    if body.fmt not in ("pdb", "dcd") or not body.dcd_path:
        raise HTTPException(400, "Export needs a trajectory and fmt pdb or dcd.")
    # Keep the file name to safe characters so it cannot point outside the outputs folder.
    safe = "".join(ch for ch in body.name if ch.isalnum() or ch in "_-") or "cluster"
    out = Path(OUTPUT_ROOT) / "clusters" / f"{safe}.{body.fmt}"
    out.parent.mkdir(parents=True, exist_ok=True)
    guarded(lambda: clustering.export_frames(body.pdb_path, body.dcd_path, body.frames, str(out)) or {})
    return FileResponse(out, filename=out.name)


class NativeBody(Trajectory):
    """Native-contact options: distance cutoff and the reference frame."""

    cutoff_ang: float = 8.0
    ref_frame: int = 0


@router.post("/native")
def native(body: NativeBody) -> dict:
    """Fraction of the reference frame's contacts kept in each frame."""
    return guarded(
        lambda: structure.native_contacts(
            body.pdb_path,
            body.dcd_path or None,
            cutoff_ang=body.cutoff_ang,
            ref_frame=body.ref_frame,
            stride=body.stride,
        )
    )


class LigandAtomsBody(Trajectory):
    """Request naming the ligand residue."""

    ligand: str = ""


class GeometryBody(Trajectory):
    """Angle or dihedral request, given as atom indices or selections."""

    kind: str = "dihedral"
    atoms: list[int] = []
    selections: list[str] = []
    degrees: bool = True


@router.post("/ligand_atoms")
def ligand_atoms(body: LigandAtomsBody) -> dict:
    """Ligand atoms plus a 2D drawing, for picking angle and dihedral atoms."""
    from verdantmol_api.science.ligand_info import picker_drawing

    return guarded(
        lambda: {
            "atoms": structure.ligand_atom_list(body.pdb_path, body.ligand),
            "drawing": picker_drawing(body.pdb_path, body.ligand),
        }
    )


@router.post("/geometry")
def geometry(body: GeometryBody) -> dict:
    """Angle or dihedral value per frame."""
    if body.kind not in ("angle", "dihedral"):
        raise HTTPException(400, "kind must be 'angle' or 'dihedral'.")
    extra = body.model_dump(exclude={"pdb_path", "dcd_path"})
    return guarded(lambda: structure.geometry_series(body.pdb_path, body.dcd_path or None, **extra))


class ValenceBody(Trajectory):
    """Selections for the ligand and the macromolecule to check."""

    ligand_selection: str = "resname LIG"
    macro_selection: str = "protein or nucleic"


@router.post("/valence")
def valence(body: ValenceBody) -> dict:
    """Flag atoms whose bond count does not fit their element."""
    from verdantmol_api.science.valence import valence_check

    return guarded(
        lambda: valence_check(
            body.pdb_path, ligand_selection=body.ligand_selection, macro_selection=body.macro_selection
        )
    )


class LigandInfoBody(Trajectory):
    """Ligand residue name and an optional formal charge override."""

    ligand: str = "LIG"
    charge: int | None = None


@router.post("/ligand_info")
def ligand_info(body: LigandInfoBody) -> dict:
    """Ligand properties report for the Ligand page."""
    from verdantmol_api.science.ligand_info import ligand_report

    return guarded(lambda: ligand_report(body.pdb_path, body.ligand, body.charge))


class LigandRmsdBody(Trajectory):
    """Request naming the ligand residue."""

    ligand: str = "LIG"


@router.post("/ligand_rmsd")
def ligand_rmsd(body: LigandRmsdBody) -> dict:
    """Ligand RMSD over the trajectory against the input structure."""
    from verdantmol_api.science.ligand_info import ligand_rmsd_vs_structure

    if not body.dcd_path:
        raise HTTPException(400, "Load a trajectory (DCD) to compute the ligand RMSD.")
    return guarded(lambda: ligand_rmsd_vs_structure(body.pdb_path, body.dcd_path, body.ligand, body.stride))


class MacroBody(Trajectory):
    """Request with an optional ligand, used for the binding-site lines."""

    ligand: str = ""


@router.post("/macro_info")
def macro_info(body: MacroBody) -> dict:
    """Macromolecule report: sequence, mass, charge and related numbers."""
    from verdantmol_api.science.macro_info import macro_report

    return guarded(lambda: macro_report(body.pdb_path, body.dcd_path, body.ligand))


class ProtonationBody(Trajectory):
    """pH at which protonation states are judged."""

    ph: float = 7.2


@router.post("/protonation")
def protonation_states(body: ProtonationBody) -> dict:
    """Per-residue pKa and protonation state, first frame compared with last."""
    from verdantmol_api.science.macro_info import protonation

    return guarded(lambda: protonation(body.pdb_path, body.dcd_path, body.ph))


class CenterBody(Trajectory):
    """Frames, and the cluster-centre frame each one is compared with."""

    frames: list[int]
    centers: list[int]


@router.post("/rmsd_to_center")
def rmsd_center(body: CenterBody) -> dict:
    """RMSD of each frame to its cluster centre."""
    from verdantmol_api.science.clustering import rmsd_to_center

    return guarded(
        lambda: {"values": rmsd_to_center(body.pdb_path, body.dcd_path, body.frames, body.centers)}
    )


@router.post("/ligand_pka")
def ligand_pka_values(body: LigandInfoBody) -> dict:
    """Predicted pKa values of the ligand's ionisable sites."""
    from verdantmol_api.science.ligand_info import ligand_pka

    return guarded(lambda: ligand_pka(body.pdb_path, body.ligand, body.charge))
