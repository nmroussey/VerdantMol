"""Ion detection and ion–water radial distribution functions.

Two pieces:

* ``find_ions`` / ``find_waters`` scan a topology for ion and water residues.
  An ion is any residue whose name is a known force-field ion spelling
  (Amber, CHARMM, GROMACS, OPLS, PDB) or, failing that, any single-atom
  residue that is not water, protein or nucleic acid.
* ``ion_water_rdf`` computes g(r) between each ion of one residue type and
  the water oxygens, per ion, plus the mean and standard deviation across
  ions, the first peak, the first minimum and the coordination number.

g(r) for ion i is the frame-averaged histogram of ion–oxygen distances
divided by the ideal-gas count in each shell, N_O · 4πr²dr / V, with V the
box volume of each frame. The running coordination number n(r) is counted
directly (the mean number of oxygens within r), so it needs no density.
"""

from __future__ import annotations

import re
from pathlib import Path

import mdtraj as md
import numpy as np

# Known ion residue names, upper-cased, mapped to (element symbol, charge).
# Covers Amber (Na+, Cl-, K+, MG, ...), CHARMM (SOD, CLA, POT, CAL, ...),
# GROMACS/OPLS (NA, CL, K, ...) and PDB HETATM codes (ZN, FE2, IOD, ...).
KNOWN_IONS: dict[str, tuple[str, int]] = {
    # monovalent cations
    "LI": ("Li", 1),
    "LI+": ("Li", 1),
    "LIT": ("Li", 1),
    "NA": ("Na", 1),
    "NA+": ("Na", 1),
    "SOD": ("Na", 1),
    "NAP": ("Na", 1),
    "K": ("K", 1),
    "K+": ("K", 1),
    "POT": ("K", 1),
    "KP": ("K", 1),
    "RB": ("Rb", 1),
    "RB+": ("Rb", 1),
    "RUB": ("Rb", 1),
    "CS": ("Cs", 1),
    "CS+": ("Cs", 1),
    "CES": ("Cs", 1),
    "TL": ("Tl", 1),
    "TL+": ("Tl", 1),
    "AG": ("Ag", 1),
    "AG+": ("Ag", 1),
    "CU1": ("Cu", 1),
    "CU+": ("Cu", 1),
    # divalent cations
    "MG": ("Mg", 2),
    "MG2": ("Mg", 2),
    "MG+2": ("Mg", 2),
    "MG2+": ("Mg", 2),
    "CA": ("Ca", 2),
    "CA2": ("Ca", 2),
    "CA+2": ("Ca", 2),
    "CA2+": ("Ca", 2),
    "CAL": ("Ca", 2),
    "ZN": ("Zn", 2),
    "ZN2": ("Zn", 2),
    "ZN+2": ("Zn", 2),
    "ZN2+": ("Zn", 2),
    "ZIN": ("Zn", 2),
    "MN": ("Mn", 2),
    "MN2": ("Mn", 2),
    "MN+2": ("Mn", 2),
    "MN2+": ("Mn", 2),
    "FE2": ("Fe", 2),
    "FE+2": ("Fe", 2),
    "FE2+": ("Fe", 2),
    "CU": ("Cu", 2),
    "CU2": ("Cu", 2),
    "CU+2": ("Cu", 2),
    "CU2+": ("Cu", 2),
    "CO": ("Co", 2),
    "CO2": ("Co", 2),
    "CO+2": ("Co", 2),
    "NI": ("Ni", 2),
    "NI2": ("Ni", 2),
    "NI+2": ("Ni", 2),
    "CD": ("Cd", 2),
    "CD2": ("Cd", 2),
    "CD+2": ("Cd", 2),
    "CAD": ("Cd", 2),
    "HG": ("Hg", 2),
    "HG2": ("Hg", 2),
    "HG+2": ("Hg", 2),
    "PB": ("Pb", 2),
    "PB2": ("Pb", 2),
    "SR": ("Sr", 2),
    "SR2": ("Sr", 2),
    "SR+2": ("Sr", 2),
    "BA": ("Ba", 2),
    "BA2": ("Ba", 2),
    "BA+2": ("Ba", 2),
    "BAR": ("Ba", 2),
    "BE": ("Be", 2),
    "BE2": ("Be", 2),
    "PT": ("Pt", 2),
    "PD": ("Pd", 2),
    # trivalent and higher
    "FE": ("Fe", 3),
    "FE3": ("Fe", 3),
    "FE+3": ("Fe", 3),
    "FE3+": ("Fe", 3),
    "AL": ("Al", 3),
    "AL3": ("Al", 3),
    "AL+3": ("Al", 3),
    "CR": ("Cr", 3),
    "CR3": ("Cr", 3),
    "LA": ("La", 3),
    "LA3": ("La", 3),
    "GD": ("Gd", 3),
    "GD3": ("Gd", 3),
    "EU": ("Eu", 3),
    "EU3": ("Eu", 3),
    "YB": ("Yb", 3),
    "TB": ("Tb", 3),
    "Y": ("Y", 3),
    "IN": ("In", 3),
    # anions
    "F": ("F", -1),
    "F-": ("F", -1),
    "FLU": ("F", -1),
    "CL": ("Cl", -1),
    "CL-": ("Cl", -1),
    "CLA": ("Cl", -1),
    "CLM": ("Cl", -1),
    "CIM": ("Cl", -1),
    "BR": ("Br", -1),
    "BR-": ("Br", -1),
    "BRO": ("Br", -1),
    "I": ("I", -1),
    "I-": ("I", -1),
    "IOD": ("I", -1),
}

# Water residue names; a residue is also water when mdtraj says so.
WATER_NAMES = {
    "HOH",
    "WAT",
    "H2O",
    "SOL",
    "TIP",
    "TIP3",
    "TIP3P",
    "TP3",
    "TIP4",
    "TIP4P",
    "TP4",
    "TIP5",
    "TIP5P",
    "TP5",
    "SPC",
    "SPCE",
    "SPC/E",
    "T3P",
    "T4P",
    "T4E",
    "OPC",
    "OPC3",
    "DOD",
    "WAT1",
}

_CHARGE_RE = re.compile(r"(\d*)([+-])$")


def _norm(name: str) -> str:
    """Residue or atom name, trimmed and upper-cased for lookups."""
    return name.strip().upper()


def _is_water(res: md.core.topology.Residue) -> bool:
    """Whether a residue is water, by MDTraj's flag or a known water name."""
    return res.is_water or _norm(res.name) in WATER_NAMES


def _charge_from_name(name: str) -> int | None:
    """Read a charge from a name such as Na+, Mg2+, CL- or ZN+2."""
    n = _norm(name)
    m = re.search(r"([+-])(\d)$", n)  # ZN+2 style
    if m:
        return int(m.group(2)) * (1 if m.group(1) == "+" else -1)
    m = _CHARGE_RE.search(n)
    if m:
        mag = int(m.group(1)) if m.group(1) else 1
        return mag if m.group(2) == "+" else -mag
    return None


def _ion_label(element: str | None, charge: int | None) -> str:
    """Pretty label such as Na⁺, Mg²⁺ or Cl⁻."""
    if not element:
        return "?"
    if charge is None or charge == 0:
        return element
    sup = {"0": "⁰", "1": "¹", "2": "²", "3": "³", "4": "⁴"}
    mag = abs(charge)
    sign = "⁺" if charge > 0 else "⁻"
    return f"{element}{'' if mag == 1 else sup.get(str(mag), str(mag))}{sign}"


_STRIP_RE = re.compile(r"[+-]?\d*[+-]?$")

# Elements that occur as monatomic ions in simulations.
ION_ELEMENTS = {sym for sym, _ in KNOWN_IONS.values()} - {"N"}


def _ion_key(name: str) -> str | None:
    """Map a residue or atom name to a KNOWN_IONS key, ignoring case and charge.

    "Na+", "na", "NA1", "Mg2+", "MG2", "ZN+2" and "Cl-" all resolve.
    """
    n = _norm(name)
    if n in KNOWN_IONS:
        return n
    stripped = _STRIP_RE.sub("", n)
    if stripped in KNOWN_IONS:
        return stripped
    # CHARMM-style 4-letter names padded with digits, e.g. "SOD1"
    stripped = stripped.rstrip("0123456789")
    return stripped if stripped in KNOWN_IONS else None


def _is_polymer(res: md.core.topology.Residue) -> bool:
    # mdtraj's residue tables flag some ion names (e.g. CAL) as protein, so a
    # lone atom is never treated as polymer.
    """Whether a residue is part of a protein or nucleic acid chain."""
    return res.n_atoms > 1 and bool(res.is_protein or getattr(res, "is_nucleic", False))


def _atom_ion(atom: md.core.topology.Atom, single: bool) -> tuple[str, int | None, str] | None:
    """(element, charge, how) when this atom looks like a monatomic ion."""
    res = atom.residue
    for name, how in ((res.name, "residue name"), (atom.name, "atom name")):
        key = _ion_key(name)
        if key is not None:
            elem, charge = KNOWN_IONS[key]
            return elem, _charge_from_name(name) or charge, how
    sym = atom.element.symbol if atom.element is not None else None
    if sym in ION_ELEMENTS:
        charge = next((c for e, c in KNOWN_IONS.values() if e == sym), None)
        return sym, charge, "element"
    if single:
        return sym, _charge_from_name(res.name), "single atom"
    return None


def ion_atoms_of(res: md.core.topology.Residue, atom_name: str = "") -> list[md.core.topology.Atom]:
    """The ion atoms of a residue: all of them when every atom is an ion
    (single-atom residues, or several ions merged into one residue such as
    a GROMACS "ION" group); only ``atom_name`` when it is given."""
    if atom_name:
        return [a for a in res.atoms if a.name == atom_name]
    if _is_water(res) or _is_polymer(res):
        return []
    single = res.n_atoms == 1
    atoms = list(res.atoms)
    ionic = [a for a in atoms if _atom_ion(a, single) is not None]
    return ionic if len(ionic) == len(atoms) else []


def find_ions(top: md.Topology) -> dict:
    """Find monatomic ions in a topology.

    An atom is an ion when its residue is not water or polymer, every atom
    of that residue looks ionic, and its residue name, atom name or element
    matches a known ion (case and charge marks ignored), or it is a lone atom.

    Args:
        top: MDTraj topology.

    Returns:
        Dict with ``ions`` (one entry per residue name + atom name, sorted by
        count: resname, atom, count, element, charge, label, source) and
        ``others`` (the remaining non-water, non-polymer residue names with
        their counts and atom counts, for manual entry).
    """
    found: dict[tuple[str, str], dict] = {}
    others: dict[str, dict] = {}
    for res in top.residues:
        if _is_water(res) or _is_polymer(res):
            continue
        atoms = ion_atoms_of(res)
        if not atoms:
            o = others.setdefault(res.name, {"resname": res.name, "count": 0, "n_atoms": res.n_atoms})
            o["count"] += 1
            continue
        single = res.n_atoms == 1
        for atom in atoms:
            elem, charge, how = _atom_ion(atom, single)  # type: ignore[misc]
            key = (res.name, atom.name)
            if key not in found:
                found[key] = {
                    "resname": res.name,
                    "atom": atom.name,
                    "count": 0,
                    "element": elem,
                    "charge": charge,
                    "label": _ion_label(elem, charge),
                    "source": how,
                }
            found[key]["count"] += 1
    ions = sorted(found.values(), key=lambda d: (-d["count"], d["resname"], d["atom"]))
    # Atom names only matter to the user when a residue name holds several.
    per_res: dict[str, int] = {}
    for d in ions:
        per_res[d["resname"]] = per_res.get(d["resname"], 0) + 1
    for d in ions:
        d["multi_atom"] = per_res[d["resname"]] > 1
    return {
        "ions": ions,
        "others": sorted(others.values(), key=lambda d: (-d["count"], d["resname"])),
    }


def known_ion_names() -> list[dict]:
    """Every recognised ion name, grouped by ion label."""
    groups: dict[str, list[str]] = {}
    for name, (elem, charge) in KNOWN_IONS.items():
        groups.setdefault(_ion_label(elem, charge), []).append(name)
    return [{"label": k, "names": sorted(v)} for k, v in sorted(groups.items())]


def find_waters(top: md.Topology) -> list[dict]:
    """List water residue types with counts and their oxygen atom name."""
    found: dict[str, dict] = {}
    for res in top.residues:
        if not _is_water(res):
            continue
        if res.name not in found:
            oxy = next(
                (a.name for a in res.atoms if a.element is not None and a.element.symbol == "O"),
                None,
            ) or next((a.name for a in res.atoms if a.name.upper().startswith("O")), "O")
            found[res.name] = {
                "resname": res.name,
                "count": 0,
                "oxygen": oxy,
                "atom_names": [a.name for a in res.atoms],
            }
        found[res.name]["count"] += 1
    return sorted(found.values(), key=lambda d: -d["count"])


def _load(pdb_path: str, dcd_path: str | None, stride: int) -> md.Trajectory:
    """Load the trajectory (every stride-th frame), or the PDB alone without one."""
    if dcd_path and Path(dcd_path).exists():
        return md.load(dcd_path, top=pdb_path, stride=max(1, stride))
    return md.load(pdb_path)


def _first_peak_and_min(r: np.ndarray, g: np.ndarray) -> tuple[int | None, int | None]:
    """Index of the first peak (g > 1, local max) and the first minimum after it."""
    if not len(g) or not np.any(g > 0):
        return None, None
    # light smoothing so bin noise does not create fake extrema
    k = np.ones(5) / 5.0
    gs = np.convolve(g, k, mode="same")
    start = int(np.argmax(g > 0))
    peak = None
    for i in range(max(start, 1), len(gs) - 1):
        if gs[i] >= gs[i - 1] and gs[i] >= gs[i + 1] and gs[i] > 1.0:
            peak = i
            break
    if peak is None:
        return None, None
    minimum = None
    for i in range(peak + 1, len(gs) - 1):
        if gs[i] <= gs[i - 1] and gs[i] <= gs[i + 1] and gs[i] < gs[peak]:
            minimum = i
            break
    # refine the peak on the raw curve within ±3 bins
    lo, hi = max(0, peak - 3), min(len(g), peak + 4)
    peak = lo + int(np.argmax(g[lo:hi]))
    return peak, minimum


def ion_water_rdf(
    pdb_path: str,
    dcd_path: str | None,
    ion_resname: str,
    *,
    ion_atom: str = "",
    water_resname: str = "",
    water_atom: str = "",
    stride: int = 1,
    r_max_ang: float = 10.0,
    bin_width_ang: float = 0.05,
) -> dict:
    """Per-ion and averaged ion–water-oxygen g(r) over a trajectory.

    Args:
        pdb_path: Topology PDB.
        dcd_path: Optional trajectory; the PDB alone is a single frame.
        ion_resname: Ion residue name to analyse.
        ion_atom: Ion atom name; empty means every ion atom of those residues.
        water_resname: Water residue name; empty means every water residue.
        water_atom: Water reference atom name; empty means each water's oxygen.
        stride: Keep every Nth frame.
        r_max_ang: Largest distance in Å (capped at half the smallest box edge).
        bin_width_ang: Histogram bin width in Å.

    Returns:
        Dict with r (bin centres, Å), ions (per-ion g, n(r), peak and CN),
        mean/std g(r) and n(r) across ions, the first peak, first minimum and
        coordination number of the mean curve, plus counts and warnings.

    Raises:
        ValueError: When no ion or no water atom matches, or bad parameters.
    """
    if not 0.01 <= bin_width_ang <= 1.0:
        raise ValueError("Bin width must be between 0.01 and 1 Å.")
    if not 1.0 <= r_max_ang <= 30.0:
        raise ValueError("r max must be between 1 and 30 Å.")

    t = _load(pdb_path, dcd_path, stride)
    top = t.topology
    warnings: list[str] = []

    ion_res = [r for r in top.residues if r.name == ion_resname]
    if not ion_res:  # forgive case: "na+" for "Na+"
        ion_res = [r for r in top.residues if _norm(r.name) == _norm(ion_resname)]
    if not ion_res:
        raise ValueError(f"No residue named {ion_resname!r} in the topology.")
    ion_atoms: list[int] = []
    ion_labels: list[str] = []
    for r in ion_res:
        atoms = ion_atoms_of(r, ion_atom)
        if not atoms and not ion_atom and r.n_atoms > 0:
            raise ValueError(
                f"Residue {ion_resname} has {r.n_atoms} atoms and does not look like an ion. "
                "Enter the ion atom name to use one atom per residue."
            )
        for a in atoms:
            ion_atoms.append(a.index)
            ion_labels.append(f"{r.name}{r.resSeq}" if r.n_atoms == 1 else f"{r.name}{r.resSeq}:{a.name}")
    if not ion_atoms:
        raise ValueError(f"No atom named {ion_atom!r} in residue {ion_resname}.")
    # Residue numbers can repeat (wrapped or shared resSeq); keep labels unique.
    if len(set(ion_labels)) < len(ion_labels):
        ion_labels = [f"{lab}#{idx + 1}" for lab, idx in zip(ion_labels, ion_atoms, strict=True)]

    water_res = [r for r in top.residues if _is_water(r) and (not water_resname or r.name == water_resname)]
    ox: list[int] = []
    for r in water_res:
        for a in r.atoms:
            if water_atom:
                if a.name == water_atom:
                    ox.append(a.index)
            elif a.element is not None and a.element.symbol == "O":
                ox.append(a.index)
    if not ox:
        what = f"{water_resname or 'water'} atom {water_atom or 'O'}"
        raise ValueError(
            f"No {what} atoms found. This topology may have been stripped of water "
            "(load a solvated topology and trajectory)."
        )
    ox_arr = np.asarray(ox, dtype=np.int64)
    n_ox = len(ox_arr)

    # Box volume per frame (nm³). Without a box, fall back to the bounding box
    # of the whole system with no periodic images.
    periodic = t.unitcell_vectors is not None and np.all(t.unitcell_volumes > 0)
    if periodic:
        vols = np.asarray(t.unitcell_volumes, dtype=float)
        half_box = 0.5 * float(np.min(t.unitcell_lengths)) * 10.0
        if r_max_ang > half_box:
            warnings.append(
                f"r max lowered from {r_max_ang:.1f} to {half_box:.1f} Å (half the smallest box edge)."
            )
            r_max_ang = half_box
    else:
        span = t.xyz.max(axis=1) - t.xyz.min(axis=1)
        vols = np.prod(span, axis=1)
        warnings.append(
            "No periodic box in this file, so g(r) is normalised by the bounding-box volume "
            "and is only approximate."
        )

    edges = np.arange(0.0, r_max_ang + bin_width_ang / 2, bin_width_ang) / 10.0  # nm
    centres_nm = 0.5 * (edges[1:] + edges[:-1])
    shell_nm3 = (4.0 / 3.0) * np.pi * (edges[1:] ** 3 - edges[:-1] ** 3)
    # Ideal count per shell averaged over frames: N_O * shell / V
    ideal = n_ox * shell_nm3 * float(np.mean(1.0 / vols))
    n_frames = t.n_frames

    g_all = np.zeros((len(ion_atoms), len(centres_nm)))
    n_all = np.zeros_like(g_all)
    for k, ia in enumerate(ion_atoms):
        pairs = np.column_stack([np.full(n_ox, ia, dtype=np.int64), ox_arr])
        # exclude a water oxygen that is the ion itself (never, but be safe)
        pairs = pairs[pairs[:, 0] != pairs[:, 1]]
        d = md.compute_distances(t, pairs, periodic=periodic)  # (frames, n_ox) nm
        hist, _ = np.histogram(d.ravel(), bins=edges)
        counts = hist / n_frames
        g_all[k] = counts / ideal
        n_all[k] = np.cumsum(counts)

    g_mean = g_all.mean(axis=0)
    g_std = g_all.std(axis=0, ddof=1) if len(ion_atoms) > 1 else np.zeros_like(g_mean)
    n_mean = n_all.mean(axis=0)
    n_std = n_all.std(axis=0, ddof=1) if len(ion_atoms) > 1 else np.zeros_like(n_mean)
    r_ang = centres_nm * 10.0
    # n(r) is counted up to each bin's outer edge
    r_edge_ang = edges[1:] * 10.0

    peak_i, min_i = _first_peak_and_min(r_ang, g_mean)
    summary = {
        "first_peak_r": float(r_ang[peak_i]) if peak_i is not None else None,
        "first_peak_g": float(g_mean[peak_i]) if peak_i is not None else None,
        "first_min_r": float(r_edge_ang[min_i]) if min_i is not None else None,
        "cn_mean": float(n_mean[min_i]) if min_i is not None else None,
        "cn_std": float(np.std(n_all[:, min_i], ddof=1))
        if min_i is not None and len(ion_atoms) > 1
        else (0.0 if min_i is not None else None),
    }
    if peak_i is None:
        warnings.append("No first peak above g(r) = 1 was found within r max.")
    elif min_i is None:
        warnings.append("No first minimum after the peak was found; raise r max for a CN.")

    ions = []
    for k, label in enumerate(ion_labels):
        pk, _ = _first_peak_and_min(r_ang, g_all[k])
        ions.append(
            {
                "label": label,
                "atom_index": int(ion_atoms[k]),
                "g": np.round(g_all[k], 5).tolist(),
                "n": np.round(n_all[k], 5).tolist(),
                "first_peak_r": float(r_ang[pk]) if pk is not None else None,
                "first_peak_g": float(g_all[k][pk]) if pk is not None else None,
                # CN at the mean curve's first minimum, so ions are comparable
                "cn": float(n_all[k][min_i]) if min_i is not None else None,
            }
        )

    return {
        "ion_resname": ion_resname,
        "ion_atom": ion_atom,
        "water_resname": water_resname or ",".join(sorted({r.name for r in water_res})),
        "water_atom": water_atom or "O",
        "n_ions": len(ion_atoms),
        "n_water_atoms": n_ox,
        "n_frames": n_frames,
        "periodic": bool(periodic),
        "bin_width_ang": bin_width_ang,
        "r_max_ang": float(r_max_ang),
        "r": np.round(r_ang, 4).tolist(),
        "r_edge": np.round(r_edge_ang, 4).tolist(),
        "g_mean": np.round(g_mean, 5).tolist(),
        "g_std": np.round(g_std, 5).tolist(),
        "n_mean": np.round(n_mean, 5).tolist(),
        "n_std": np.round(n_std, 5).tolist(),
        "summary": summary,
        "ions": ions,
        "warnings": warnings,
    }
