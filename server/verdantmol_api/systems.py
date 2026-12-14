"""Opening a topology (+ optional trajectory) and describing what is in it.

Used by the Load page: it checks the files before the user moves on and
returns the summary the shell shows (frames, residues, ligands, ions,
water).
"""

from collections import Counter
from pathlib import Path

import mdtraj as md

from verdantmol_api.config import TOPOLOGY_EXTENSIONS, TRAJECTORY_EXTENSIONS
from verdantmol_api.science.contact_frequency import ligand_names
from verdantmol_api.science.ion_rdf import find_ions

_WATER_RESNAMES = frozenset(
    {"HOH", "WAT", "TIP3", "TIP3P", "TIP4", "TIP4P", "TIP5P", "SOL", "SPC", "T3P", "H2O"}
)


class LoadError(ValueError):
    """A file the user picked cannot be used; the message says why."""


def _ext(path: Path) -> str:
    """Lower-case extension without the dot, e.g. 'pdb'."""
    return path.suffix.lower().lstrip(".")


def _readable(path_text: str, role: str, allowed: frozenset[str]) -> Path:
    """Return the path if it exists, is a file of an accepted format and can be read.

    Raises LoadError with a message naming the role ('topology' or
    'trajectory') when it cannot be used.
    """
    if not path_text or not path_text.strip():
        raise LoadError(f"No {role} file was given.")
    path = Path(path_text.strip()).expanduser()
    if not path.exists():
        raise LoadError(f"The {role} file does not exist: {path}")
    if not path.is_file():
        raise LoadError(f"The {role} path is a folder, not a file: {path}")
    if _ext(path) not in allowed:
        kinds = ", ".join(sorted(allowed))
        raise LoadError(f"{path.name} is not a {role} format VerdantMol reads ({kinds}).")
    try:
        # Reading one byte catches permission errors that exists() does not.
        with path.open("rb") as fh:
            fh.read(1)
    except OSError as e:
        raise LoadError(f"The {role} file cannot be read: {e}") from e
    return path


def count_frames(trajectory: Path, topology: md.Topology) -> tuple[int, int]:
    """Number of frames and atoms per frame, without holding the whole file."""
    try:
        with md.open(str(trajectory)) as handle:
            frames = len(handle)
            head = handle.read(n_frames=1)
        xyz = head[0] if isinstance(head, tuple) else head
        return frames, int(xyz.shape[1])
    # Some formats cannot report their length or be read by handle: count frames by streaming small
    # chunks instead.
    except (TypeError, NotImplementedError, OSError, ValueError, AttributeError, IndexError):
        frames, atoms = 0, topology.n_atoms
        for chunk in md.iterload(str(trajectory), top=topology, chunk=200):
            frames += chunk.n_frames
            atoms = chunk.n_atoms
        return frames, atoms


def _composition(top: md.Topology) -> dict:
    """Count protein, nucleic and water residues and name the system kind."""
    protein = sum(1 for r in top.residues if r.is_protein)
    nucleic = sum(1 for r in top.residues if r.is_nucleic)
    waters = sum(1 for r in top.residues if r.name.upper() in _WATER_RESNAMES or r.is_water)
    if protein and nucleic:
        kind = "protein + nucleic"
    elif protein:
        kind = "protein"
    elif nucleic:
        kind = "nucleic"
    else:
        kind = "other"
    # Chains made only of water, ions or ligands are not counted as macromolecule chains.
    chains = sum(1 for c in top.chains if any(r.is_protein or r.is_nucleic for r in c.residues))
    return {
        "kind": kind,
        "protein_residues": protein,
        "nucleic_residues": nucleic,
        "macro_chains": chains,
        "water_residues": waters,
    }


def describe_system(topology_path: str, trajectory_path: str | None) -> dict:
    """Check the files and summarise the system.

    Raises:
        LoadError: With a plain-language reason when a file is missing,
            unreadable, in an unknown format, or does not match the other.
    """
    top_file = _readable(topology_path, "topology", TOPOLOGY_EXTENSIONS)
    try:
        top = md.load_topology(str(top_file))
    except Exception as e:  # mdtraj raises many types for a bad file
        raise LoadError(f"{top_file.name} could not be read as a topology: {e}") from e

    traj_file: Path | None = None
    if trajectory_path and trajectory_path.strip():
        traj_file = _readable(trajectory_path, "trajectory", TRAJECTORY_EXTENSIONS)
        try:
            n_frames, n_atoms = count_frames(traj_file, top)
        except Exception as e:
            raise LoadError(f"{traj_file.name} could not be read as a trajectory: {e}") from e
        if n_atoms != top.n_atoms:
            raise LoadError(
                f"{traj_file.name} has {n_atoms} atoms per frame but {top_file.name} has "
                f"{top.n_atoms}. Pick the topology that belongs to this trajectory."
            )
    else:
        n_frames = 1

    ions = find_ions(top)["ions"]
    resname_counts = Counter(r.name for r in top.residues)
    ligands = ligand_names(top)
    return {
        "topology": str(top_file),
        "trajectory": str(traj_file) if traj_file else None,
        "n_frames": n_frames,
        "n_atoms": top.n_atoms,
        "n_residues": top.n_residues,
        "ligands": [{"resname": name, "count": resname_counts[name]} for name in ligands],
        "ions": [{"resname": i["resname"], "count": i["count"], "label": i["label"]} for i in ions],
        **_composition(top),
    }
