"""What the "How can I help?" assistant knows about VerdantMol's tools.

Each entry says what a tool is for, where it lives in the app and what the
loaded system needs for it to work. The assistant only ever recommends ids
from this list, and only those that fit the loaded system.

When you add a tool to the Analysis list (web AnalysisScreen.tsx), add it
here too: tests/test_assistant.py checks the two lists match.
"""

from dataclasses import dataclass

from pydantic import BaseModel, Field

# Where a tool lives: "analysis" tools open in the Analysis tab; the others
# are pages the web app navigates to.
PLACES = {
    "analysis": "Simulation Analysis > Analysis",
    "viewer": "Simulation Analysis > Viewer",
    "md": "MD Setup",
    "convert": "File Converter",
}


@dataclass(frozen=True)
class GuideEntry:
    id: str
    label: str
    place: str
    purpose: str
    # "protein", "nucleic", "ligand", "trajectory" (more than one frame) or
    # "water_ions"; empty means any loaded system.
    needs: tuple[str, ...] = ()


_LISTED: tuple[GuideEntry, ...] = (
    GuideEntry(
        "summary",
        "Create master summary file",
        "analysis",
        "Run several analyses in one go and get one PDF report (plus optional CSV/PNG files).",
    ),
    GuideEntry(
        "rmsd",
        "RMSD",
        "analysis",
        "How far each frame drifts from a reference structure; shows whether the system has settled. "
        "Also ligand RMSD with symmetry correction.",
    ),
    GuideEntry(
        "rmsf",
        "RMSF",
        "analysis",
        "How much each residue fluctuates; finds flexible loops and termini.",
        ("trajectory",),
    ),
    GuideEntry(
        "rg",
        "Radius of Gyration",
        "analysis",
        "Compactness over time; rising values mean unfolding or opening.",
    ),
    GuideEntry(
        "sasa",
        "SASA",
        "analysis",
        "Solvent-exposed surface per residue or of the ligand; shows burial in a pocket.",
    ),
    GuideEntry(
        "com",
        "COM Distance",
        "analysis",
        "Distance between the centres of two groups, e.g. protein and ligand; growing means unbinding.",
    ),
    GuideEntry(
        "cluster",
        "Clustering",
        "analysis",
        "Groups similar frames (PCA + k-means or Ward) to find the main conformations.",
        ("trajectory",),
    ),
    GuideEntry(
        "dssp",
        "DSSP",
        "analysis",
        "Secondary structure (helix, strand, coil) per residue over time.",
        ("protein",),
    ),
    GuideEntry(
        "phipsi", "Phi/Psi", "analysis", "Backbone dihedral distributions for chosen residues.", ("protein",)
    ),
    GuideEntry(
        "chi",
        "Chi Analysis",
        "analysis",
        "Side-chain dihedral (rotamer) distributions; shows rotamer flips.",
        ("protein",),
    ),
    GuideEntry(
        "contacts",
        "Contact Map",
        "analysis",
        "How often residue pairs, or residues and the ligand, are in contact.",
    ),
    GuideEntry(
        "native",
        "Native Contacts",
        "analysis",
        "Fraction of the starting structure's contacts kept over time (fold stability).",
    ),
    GuideEntry(
        "prolif",
        "Interaction Map (ProLIF)",
        "analysis",
        "Ligand-protein interactions per frame: H-bonds, salt bridges, pi-stacking, hydrophobic.",
        ("ligand",),
    ),
    GuideEntry(
        "rdf",
        "Ion–Water RDF",
        "analysis",
        "How water is arranged around ions: g(r) and coordination number.",
        ("water_ions",),
    ),
    GuideEntry(
        "rama",
        "Ramachandran Plot",
        "analysis",
        "Phi/psi of every residue against allowed regions; checks backbone geometry.",
        ("protein",),
    ),
    GuideEntry(
        "pkatraj",
        "pKa Trajectory",
        "analysis",
        "PROPKA pKa of titratable residues per frame; flags protonation states that may be wrong.",
        ("protein",),
    ),
    GuideEntry(
        "valence",
        "Valence Check",
        "analysis",
        "Finds atoms with impossible bond counts; a sanity check of a prepared structure.",
        ("ligand",),
    ),
    GuideEntry("dihedral", "Dihedral", "analysis", "Any 4-atom torsion angle over time."),
    GuideEntry("angle", "Angle", "analysis", "Any 3-atom angle over time."),
    GuideEntry(
        "viewer",
        "Viewer",
        "viewer",
        "3D view and playback of the trajectory, selections, measurements, structure alignment "
        "and water/ligand density maps.",
    ),
    GuideEntry(
        "macro",
        "Macromolecule information",
        "analysis",
        "Sequence, mass, pI, charge, hydrophobicity and disulfides of the protein; "
        "downloadable as a PDF summary.",
        ("protein",),
    ),
    GuideEntry(
        "ligand_info",
        "Ligand information",
        "analysis",
        "Ligand properties (weight, logP, drug-likeness, pKa) and its RMSD in the run; "
        "downloadable as a PDF summary.",
        ("ligand",),
    ),
    GuideEntry(
        "md_setup", "MD Setup", "md", "Build, test and run a new OpenMM simulation from a prepared PDB."
    ),
    GuideEntry(
        "convert",
        "File Converter",
        "convert",
        "Convert trajectories between formats (DCD, XTC, ...), and join, slice or strip DCD files.",
    ),
)

# Alphabetical by name within each place (the Analysis tools, the viewer, ...).
_PLACE_ORDER = list(dict.fromkeys(g.place for g in _LISTED))
GUIDE: tuple[GuideEntry, ...] = tuple(
    sorted(_LISTED, key=lambda g: (_PLACE_ORDER.index(g.place), g.label.casefold()))
)

BY_ID = {g.id: g for g in GUIDE}


class SystemFacts(BaseModel):
    """What the browser already knows about the loaded system. Only counts and
    residue names: no file paths or coordinates."""

    loaded: bool = True
    protein_residues: int = Field(0, ge=0)
    nucleic_residues: int = Field(0, ge=0)
    ligands: list[str] = Field(default_factory=list, max_length=20)
    water_residues: int = Field(0, ge=0)
    ions: int = Field(0, ge=0)
    n_frames: int = Field(0, ge=0)


NEED_TEXT = {
    "protein": "needs a protein",
    "nucleic": "needs DNA or RNA",
    "ligand": "needs a ligand",
    "trajectory": "needs a trajectory with several frames",
    "water_ions": "needs water and ions",
}


def missing(entry: GuideEntry, facts: SystemFacts | None) -> str | None:
    """Why `entry` cannot run on this system, or None when it can (or when
    no system is loaded, in which case anything may apply)."""
    if facts is None or not facts.loaded:
        return None
    have = {
        "protein": facts.protein_residues > 0,
        "nucleic": facts.nucleic_residues > 0,
        "ligand": bool(facts.ligands),
        "trajectory": facts.n_frames > 1,
        "water_ions": facts.water_residues > 0 and facts.ions > 0,
    }
    for need in entry.needs:
        if not have[need]:
            return NEED_TEXT[need]
    return None


def describe(facts: SystemFacts | None) -> str:
    """One line describing the system, as the assistant sees it."""
    if facts is None or not facts.loaded:
        return "No system loaded yet."
    parts = []
    if facts.protein_residues:
        parts.append(f"protein ({facts.protein_residues} residues)")
    if facts.nucleic_residues:
        parts.append(f"DNA/RNA ({facts.nucleic_residues} residues)")
    parts.append(f"ligand {', '.join(facts.ligands)}" if facts.ligands else "no ligand")
    parts.append("water" if facts.water_residues else "no water")
    parts.append(f"{facts.ions} ions" if facts.ions else "no ions")
    parts.append(f"{facts.n_frames} frames" if facts.n_frames > 1 else "a single structure (no trajectory)")
    return "Loaded system: " + ", ".join(parts) + "."
