"""Which analyses the master summary can run, and how each one is called.

Every entry reuses the request model of the tool's own endpoint, so the
parameters are checked by exactly the same rules as on the tool's page,
and calls the same science function the endpoint calls.
"""

from collections.abc import Callable
from dataclasses import dataclass

from pydantic import BaseModel

from verdantmol_api.endpoints.ion_rdf import IonRdfRequest
from verdantmol_api.endpoints.stability import ComBody, LigandBody, RmsdBody, SasaBody, Trajectory, sasa_task
from verdantmol_api.endpoints.structure import (
    ChiBody,
    ClusterBody,
    GeometryBody,
    NativeBody,
    ResidueBody,
    ValenceBody,
)
from verdantmol_api.endpoints.structure_tools import ContactBody, RamaBody
from verdantmol_api.endpoints.tasks import PkaTrajBody, ProlifBody


@dataclass(frozen=True)
class Analysis:
    """One analysis the summary can run: its id, label, tab group, request model
    and the function that runs it.
    """

    id: str
    label: str
    group: str
    body: type[BaseModel]
    compute: Callable[[BaseModel], dict]
    # Extra checks the tool's page makes in the browser before it runs.
    precheck: Callable[[BaseModel], str | None] = lambda _b: None
    # Settings that differ from the tool page's defaults when the summary runs it.
    defaults: dict | None = None


def _paths(b) -> tuple[str, str | None]:
    """Topology and trajectory paths from a request (empty trajectory means none)."""
    return b.pdb_path, b.dcd_path or None


def _extra(b: BaseModel) -> dict:
    """Every request field except the two paths, as keyword arguments."""
    return b.model_dump(exclude={"pdb_path", "dcd_path"})


# Each runner imports its science module when called, so building this list stays cheap and the
# server starts quickly.
def _rmsd(b: RmsdBody) -> dict:
    """RMSD per frame."""
    from verdantmol_api.science.stability import rmsd

    return rmsd(*_paths(b), **_extra(b))


def _rmsf(b: Trajectory) -> dict:
    """RMSF per residue."""
    from verdantmol_api.science.stability import rmsf

    return rmsf(*_paths(b), stride=b.stride)


def _rg(b: LigandBody) -> dict:
    """Radius of gyration per frame."""
    from verdantmol_api.science.stability import radius_of_gyration

    return radius_of_gyration(*_paths(b), stride=b.stride, ligand=b.ligand)


def _com(b: ComBody) -> dict:
    """Centre-of-mass distance per frame."""
    from verdantmol_api.science.stability import com_distance

    return com_distance(*_paths(b), **_extra(b))


def _cluster(b: ClusterBody) -> dict:
    """Conformational clustering."""
    from verdantmol_api.science.clustering import cluster

    return cluster(b.pdb_path, b.dcd_path, **_extra(b))


def _dssp(b: Trajectory) -> dict:
    """Secondary structure per residue and frame."""
    from verdantmol_api.science.structure import dssp

    return dssp(*_paths(b), stride=b.stride)


def _phipsi(b: ResidueBody) -> dict:
    """Backbone phi/psi angles."""
    from verdantmol_api.science.structure import phi_psi

    return phi_psi(*_paths(b), resids=b.resids, stride=b.stride)


def _chi(b: ChiBody) -> dict:
    """Side-chain chi angles."""
    from verdantmol_api.science.structure import chi_angles

    return chi_angles(*_paths(b), resids=b.resids, which=b.which, stride=b.stride)


def _contacts(b: ContactBody) -> dict:
    """Contact frequency map."""
    from verdantmol_api.science.contact_frequency import contact_frequency

    options = _extra(b)
    options["stride"] = max(1, options["stride"])
    return contact_frequency(*_paths(b), **options)


def _native(b: NativeBody) -> dict:
    """Fraction of native contacts."""
    from verdantmol_api.science.structure import native_contacts

    return native_contacts(*_paths(b), cutoff_ang=b.cutoff_ang, ref_frame=b.ref_frame, stride=b.stride)


def _prolif(b: ProlifBody) -> dict:
    """ProLIF interaction fingerprint."""
    from verdantmol_api.science.interactions import interaction_fingerprint

    # job picks map, plot or both; a PDF holds images, so the map is drawn as a static PNG.
    return interaction_fingerprint(
        *_paths(b),
        ligand=b.ligand,
        stride=max(1, b.stride),
        first=max(0, b.first),
        last=b.last,
        threshold=b.threshold,
        job=b.job,
        map_png=b.job in ("map", "both"),
    )


def _rdf(b: IonRdfRequest) -> dict:
    """Ion-water radial distribution function."""
    from verdantmol_api.science.ion_rdf import ion_water_rdf

    return ion_water_rdf(
        b.pdb_path,
        b.dcd_path,
        b.ion_resname,
        ion_atom=b.ion_atom,
        water_resname=b.water_resname,
        water_atom=b.water_atom,
        stride=max(1, b.stride),
        r_max_ang=b.r_max_ang,
        bin_width_ang=b.bin_width_ang,
    )


def _rama(b: RamaBody) -> dict:
    """Ramachandran data."""
    from verdantmol_api.science.ramachandran import ramachandran

    return ramachandran(
        b.pdb_path, b.dcd_path, selection=b.selection, first=b.first, last=b.last, stride=max(1, b.stride)
    )


def _pkatraj(b: PkaTrajBody) -> dict:
    """Residue pKa values over the trajectory."""
    from verdantmol_api.science.macro_info import pka_trajectory

    return pka_trajectory(*_paths(b), stride=b.stride, ph=b.ph)


def _valence(b: ValenceBody) -> dict:
    """Valence check of the ligand and macromolecule."""
    from verdantmol_api.science.valence import valence_check

    return valence_check(b.pdb_path, ligand_selection=b.ligand_selection, macro_selection=b.macro_selection)


def _geometry(b: GeometryBody) -> dict:
    """Angle or dihedral series."""
    from verdantmol_api.science.structure import geometry_series

    return geometry_series(*_paths(b), **_extra(b))


class DihedralBody(GeometryBody):
    """Geometry request that defaults to a dihedral."""

    kind: str = "dihedral"


class AngleBody(GeometryBody):
    """Geometry request that defaults to an angle."""

    kind: str = "angle"


def _needs_resids(b) -> str | None:
    """Message when no residues were picked, else None."""
    return None if b.resids else "Pick one or more residues first."


def _sasa_check(b: SasaBody) -> str | None:
    """Message when SASA has nothing to measure, else None."""
    if not b.resids and not b.include_ligand and not b.buried:
        return "Pick one or more residues, or include the ligand."
    return None


def _geometry_check(b: GeometryBody) -> str | None:
    """Message unless exactly 3 (angle) or 4 (dihedral) atoms were picked."""
    need = 3 if b.kind == "angle" else 4
    picked = b.atoms if b.atoms else [s for s in b.selections if s.strip()]
    if len(picked) != need:
        return f"Pick {need} atoms."
    return None


_LISTED: list[Analysis] = [
    Analysis("rmsd", "RMSD", "Motion", RmsdBody, _rmsd),
    Analysis("rmsf", "RMSF", "Motion", Trajectory, _rmsf),
    Analysis("rg", "Radius of Gyration", "Shape", LigandBody, _rg),
    Analysis("sasa", "SASA", "Shape", SasaBody, lambda b: sasa_task(b.model_dump()), _sasa_check),
    Analysis("com", "COM Distance", "Shape", ComBody, _com),
    Analysis(
        "cluster",
        "Clustering",
        "Motion",
        ClusterBody,
        _cluster,
        lambda b: None if b.dcd_path else "Clustering needs a trajectory.",
    ),
    Analysis("dssp", "DSSP", "Torsions", Trajectory, _dssp),
    Analysis("phipsi", "Phi/Psi", "Torsions", ResidueBody, _phipsi, _needs_resids),
    Analysis(
        "chi",
        "Chi Analysis",
        "Torsions",
        ChiBody,
        _chi,
        lambda b: _needs_resids(b) or (None if b.which else "Tick at least one χ angle."),
    ),
    Analysis("contacts", "Contact Map", "Contacts", ContactBody, _contacts),
    Analysis("native", "Native Contacts", "Contacts", NativeBody, _native),
    Analysis(
        "prolif",
        "Interaction Map · ProLIF",
        "Contacts",
        ProlifBody,
        _prolif,
        defaults={"job": "both"},  # map and plot, unless the form picks one
    ),
    Analysis(
        "rdf",
        "Ion–Water RDF",
        "Contacts",
        IonRdfRequest,
        _rdf,
        lambda b: None if b.ion_resname.strip() else "Choose an ion.",
    ),
    Analysis("rama", "Ramachandran Plot", "Torsions", RamaBody, _rama),
    Analysis("pkatraj", "pKa Trajectory", "Chemistry", PkaTrajBody, _pkatraj),
    Analysis("valence", "Valence Check", "Chemistry", ValenceBody, _valence),
    Analysis("dihedral", "Dihedral", "Torsions", DihedralBody, _geometry, _geometry_check),
    Analysis("angle", "Angle", "Torsions", AngleBody, _geometry, _geometry_check),
]

# Groups are in the order of the page's tabs; inside a group
# the analyses are alphabetical by name, like the Analysis page's tool chips.
_GROUPS = ["Motion", "Shape", "Torsions", "Contacts", "Chemistry"]
ANALYSES: list[Analysis] = sorted(_LISTED, key=lambda a: (_GROUPS.index(a.group), a.label.casefold()))

BY_ID: dict[str, Analysis] = {a.id: a for a in ANALYSES}
