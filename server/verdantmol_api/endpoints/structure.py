"""Structure tools added in wave 3: DSSP."""

from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from verdantmol_api.config import OUTPUT_ROOT
from verdantmol_api.endpoints.stability import Trajectory, guarded
from verdantmol_api.science import clustering, nucleic, structure

router = APIRouter(prefix="/api/structure", tags=["structure"])


@router.post("/dssp")
def dssp(body: Trajectory) -> dict:
    return guarded(lambda: structure.dssp(body.pdb_path, body.dcd_path or None, stride=body.stride))


class ResidueBody(Trajectory):
    resids: list[int] = []


class ChiBody(ResidueBody):
    which: list[int] = [1]


@router.post("/phipsi")
def phipsi(body: ResidueBody) -> dict:
    return guarded(
        lambda: structure.phi_psi(
            body.pdb_path, body.dcd_path or None, resids=body.resids, stride=body.stride
        )
    )


@router.post("/chi")
def chi(body: ChiBody) -> dict:
    return guarded(
        lambda: structure.chi_angles(
            body.pdb_path, body.dcd_path or None, resids=body.resids, which=body.which, stride=body.stride
        )
    )


class ClusterBody(Trajectory):
    n_clusters: int = 5
    method: str = "kmeans"
    align: bool = True
    on: str = "alignment"
    ligand: str = ""
    resids: list[int] = []


class ExportBody(Trajectory):
    frames: list[int]
    fmt: str = "pdb"
    name: str = "cluster"


@router.post("/cluster")
def cluster(body: ClusterBody) -> dict:
    if not body.dcd_path:
        raise HTTPException(400, "Clustering needs a trajectory.")
    extra = body.model_dump(exclude={"pdb_path", "dcd_path"})
    return guarded(lambda: clustering.cluster(body.pdb_path, body.dcd_path, **extra))


@router.post("/cluster/export")
def cluster_export(body: ExportBody) -> FileResponse:
    if body.fmt not in ("pdb", "dcd") or not body.dcd_path:
        raise HTTPException(400, "Export needs a trajectory and fmt pdb or dcd.")
    safe = "".join(ch for ch in body.name if ch.isalnum() or ch in "_-") or "cluster"
    out = Path(OUTPUT_ROOT) / "clusters" / f"{safe}.{body.fmt}"
    out.parent.mkdir(parents=True, exist_ok=True)
    guarded(lambda: clustering.export_frames(body.pdb_path, body.dcd_path, body.frames, str(out)) or {})
    return FileResponse(out, filename=out.name)


class PairsBody(Trajectory):
    pairs: list[list[int]] = []


class TopologyBody(Trajectory):
    pass


@router.post("/nucleotides")
def nucleotides(body: TopologyBody) -> dict:
    def compute() -> dict:
        import mdtraj as md

        top = md.load_topology(body.pdb_path)
        return {"nucleotides": nucleic.nucleotides(top), "suggested": nucleic.suggest_pairs(body.pdb_path)}

    return guarded(compute)


@router.post("/watson_crick")
def watson_crick(body: PairsBody) -> dict:
    return guarded(
        lambda: nucleic.watson_crick(
            body.pdb_path, body.dcd_path or None, pairs=body.pairs, stride=body.stride
        )
    )


class NativeBody(Trajectory):
    cutoff_ang: float = 8.0
    ref_frame: int = 0


@router.post("/native")
def native(body: NativeBody) -> dict:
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
    ligand: str = ""


class GeometryBody(Trajectory):
    kind: str = "dihedral"
    atoms: list[int] = []
    selections: list[str] = []
    degrees: bool = True


@router.post("/ligand_atoms")
def ligand_atoms(body: LigandAtomsBody) -> dict:
    from verdantmol_api.science.ligand_info import picker_drawing

    return guarded(
        lambda: {
            "atoms": structure.ligand_atom_list(body.pdb_path, body.ligand),
            "drawing": picker_drawing(body.pdb_path, body.ligand),
        }
    )


@router.post("/geometry")
def geometry(body: GeometryBody) -> dict:
    if body.kind not in ("angle", "dihedral"):
        raise HTTPException(400, "kind must be 'angle' or 'dihedral'.")
    extra = body.model_dump(exclude={"pdb_path", "dcd_path"})
    return guarded(lambda: structure.geometry_series(body.pdb_path, body.dcd_path or None, **extra))


class ValenceBody(Trajectory):
    ligand_selection: str = "resname LIG"
    macro_selection: str = "protein or nucleic"


@router.post("/valence")
def valence(body: ValenceBody) -> dict:
    from verdantmol_api.science.valence import valence_check

    return guarded(
        lambda: valence_check(
            body.pdb_path, ligand_selection=body.ligand_selection, macro_selection=body.macro_selection
        )
    )


class LigandInfoBody(Trajectory):
    ligand: str = "LIG"
    charge: int | None = None


@router.post("/ligand_info")
def ligand_info(body: LigandInfoBody) -> dict:
    from verdantmol_api.science.ligand_info import ligand_report

    return guarded(lambda: ligand_report(body.pdb_path, body.ligand, body.charge))


class LigandRmsdBody(Trajectory):
    ligand: str = "LIG"


@router.post("/ligand_rmsd")
def ligand_rmsd(body: LigandRmsdBody) -> dict:
    from verdantmol_api.science.ligand_info import ligand_rmsd_vs_structure

    if not body.dcd_path:
        raise HTTPException(400, "Load a trajectory (DCD) to compute the ligand RMSD.")
    return guarded(lambda: ligand_rmsd_vs_structure(body.pdb_path, body.dcd_path, body.ligand, body.stride))


class MacroBody(Trajectory):
    ligand: str = ""


@router.post("/macro_info")
def macro_info(body: MacroBody) -> dict:
    from verdantmol_api.science.macro_info import macro_report

    return guarded(lambda: macro_report(body.pdb_path, body.dcd_path, body.ligand))


class ProtonationBody(Trajectory):
    ph: float = 7.2


@router.post("/protonation")
def protonation_states(body: ProtonationBody) -> dict:
    from verdantmol_api.science.macro_info import protonation

    return guarded(lambda: protonation(body.pdb_path, body.dcd_path, body.ph))


class CenterBody(Trajectory):
    frames: list[int]
    centers: list[int]


@router.post("/rmsd_to_center")
def rmsd_center(body: CenterBody) -> dict:
    from verdantmol_api.science.clustering import rmsd_to_center

    return guarded(
        lambda: {"values": rmsd_to_center(body.pdb_path, body.dcd_path, body.frames, body.centers)}
    )


@router.post("/ligand_pka")
def ligand_pka_values(body: LigandInfoBody) -> dict:
    from verdantmol_api.science.ligand_info import ligand_pka

    return guarded(lambda: ligand_pka(body.pdb_path, body.ligand, body.charge))
