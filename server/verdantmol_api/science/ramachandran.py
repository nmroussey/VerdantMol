"""Whole-protein Ramachandran data.

Backbone phi/psi for every selected residue in every chosen frame, with
each residue's class (general, glycine, proline, pre-proline) and
smooth approximate favoured/allowed region maps per class.

The region maps are built from wrapped 2D Gaussians placed on the
well-known basins (right- and left-handed helix, beta, PPII, ...).
They are a visual guide in the spirit of the MolProbity plots, not the
MolProbity Top8000 contours themselves.
"""

from pathlib import Path

import mdtraj as md
import numpy as np

GRID_DEG = 2
CLASSES = ("general", "glycine", "proline", "preproline")

# (phi, psi, sd_phi, sd_psi, weight) in degrees.
_BASINS: dict[str, list[tuple[float, float, float, float, float]]] = {
    "general": [
        (-63, -43, 14, 14, 1.0),
        (-90, -15, 30, 28, 0.45),
        (-120, 130, 28, 25, 0.9),
        (-70, 145, 16, 22, 0.7),
        (-150, 165, 25, 18, 0.45),
        (-80, 75, 18, 20, 0.12),
        (62, 40, 12, 16, 0.3),
        (60, -140, 15, 18, 0.03),
    ],
    "glycine": [
        (-63, -43, 16, 16, 0.6),
        (63, 43, 16, 16, 0.6),
        (-85, 0, 25, 25, 0.35),
        (85, 0, 25, 25, 0.35),
        (-80, 175, 25, 25, 0.8),
        (80, -175, 25, 25, 0.8),
        (-150, 170, 25, 20, 0.4),
        (150, -170, 25, 20, 0.4),
    ],
    "proline": [
        (-65, -33, 13, 17, 1.0),
        (-65, 145, 13, 22, 1.0),
        (-80, 70, 10, 15, 0.12),
    ],
    "preproline": [
        (-120, 140, 26, 24, 1.0),
        (-70, 145, 15, 20, 0.8),
        (-60, -40, 12, 15, 0.55),
        (-140, 75, 18, 18, 0.15),
        (60, 45, 12, 12, 0.08),
    ],
}
FAVOURED = 0.15
ALLOWED = 0.02


def _wrap(d: np.ndarray) -> np.ndarray:
    """Wrap angles in degrees into [-180, 180)."""
    return (d + 180.0) % 360.0 - 180.0


def _field(cls: str, phi: np.ndarray, psi: np.ndarray) -> np.ndarray:
    """Normalised basin density (max 1) at the given angles."""
    out = np.zeros(np.broadcast(phi, psi).shape)
    for p0, s0, sp, ss, w in _BASINS[cls]:
        out += w * np.exp(-0.5 * ((_wrap(phi - p0) / sp) ** 2 + (_wrap(psi - s0) / ss) ** 2))
    return out


def _levels(cls: str) -> tuple[np.ndarray, float]:
    """0/1/2 (outside/allowed/favoured) grid, rows = psi, cols = phi."""
    centres = np.arange(-180 + GRID_DEG / 2, 180, GRID_DEG)
    phi, psi = np.meshgrid(centres, centres)
    f = _field(cls, phi, psi)
    peak = float(f.max())
    f = f / peak
    lv = np.zeros(f.shape, dtype=np.int8)
    lv[f >= ALLOWED] = 1
    lv[f >= FAVOURED] = 2
    return lv, peak


_LEVELS = {c: _levels(c) for c in CLASSES}


def _classify(phi: np.ndarray, psi: np.ndarray, cls: str) -> np.ndarray:
    """Region per point: 2 favoured, 1 allowed, 0 outlier.

    The reference density for the residue class is scaled to its peak and
    compared with the FAVOURED and ALLOWED levels.
    """
    _, peak = _LEVELS[cls]
    f = _field(cls, phi, psi) / peak
    return np.where(f >= FAVOURED, 2, np.where(f >= ALLOWED, 1, 0))


def ramachandran(
    pdb_path: str,
    dcd_path: str | None,
    *,
    selection: str = "protein",
    first: int | None = None,
    last: int | None = None,
    stride: int = 1,
) -> dict:
    """Per-frame phi/psi for the selected residues.

    Args:
        pdb_path: Topology PDB.
        dcd_path: Trajectory, or None for the PDB's frames.
        selection: MDTraj selection of residues to include.
        first: First frame (1-based, inclusive) or None.
        last: Last frame (1-based, inclusive) or None.
        stride: Keep every Nth frame in the window.

    Returns:
        Dict with residues (label, position, class, pct_favoured,
        pct_allowed), frame_numbers (1-based), phi and psi
        (frames x residues, degrees), backgrounds (per class: rows of
        "0"/"1"/"2" level strings, psi from -180 upward), grid_deg and
        summary percentages per class.

    Raises:
        ValueError: On an empty selection or frame window.
    """
    top = md.load_topology(pdb_path)
    sel = set(top.select(selection.strip() or "protein").tolist())
    if not sel:
        raise ValueError("The selection matched no atoms.")
    bb = np.array(
        [a.index for a in top.atoms if a.residue.is_protein and a.name in ("N", "CA", "C")],
        dtype=int,
    )
    if len(bb) == 0:
        raise ValueError("No protein backbone found.")
    if dcd_path and Path(dcd_path).exists():
        traj = md.load(dcd_path, top=pdb_path, atom_indices=bb)
    else:
        traj = md.load(pdb_path, atom_indices=bb)
    total = traj.n_frames
    lo = max(1, first or 1) - 1
    hi = min(total, last or total)
    if lo >= hi:
        raise ValueError(f"Empty frame window (the trajectory has {total} frames).")
    step = max(1, stride)
    frame_numbers = list(range(lo + 1, hi + 1, step))
    traj = traj[lo:hi:step]

    phi_idx, phi = md.compute_phi(traj)
    psi_idx, psi = md.compute_psi(traj)
    sub = traj.topology
    phi_res = {sub.atom(int(q[1])).residue.index: k for k, q in enumerate(phi_idx)}
    psi_res = {sub.atom(int(q[1])).residue.index: k for k, q in enumerate(psi_idx)}

    residues = list(sub.residues)
    cols_phi, cols_psi, info = [], [], []
    for i, res in enumerate(residues):
        if res.index not in phi_res or res.index not in psi_res:
            continue
        ca = next((a for a in res.atoms if a.name == "CA"), None)
        if ca is None or int(bb[ca.index]) not in sel:
            continue
        nxt = residues[i + 1] if i + 1 < len(residues) else None
        if res.name == "GLY":
            cls = "glycine"
        elif res.name == "PRO":
            cls = "proline"
        elif nxt is not None and nxt.name == "PRO" and nxt.chain.index == res.chain.index:
            cls = "preproline"
        else:
            cls = "general"
        f = np.degrees(phi[:, phi_res[res.index]])
        s = np.degrees(psi[:, psi_res[res.index]])
        lv = _classify(f, s, cls)
        orig = top.atom(int(bb[ca.index])).residue
        cols_phi.append(f)
        cols_psi.append(s)
        info.append(
            {
                "label": f"{orig.name}{orig.resSeq}",
                "position": len(info) + 1,
                "class": cls,
                "pct_favoured": round(100 * float((lv == 2).mean()), 1),
                "pct_allowed": round(100 * float((lv >= 1).mean()), 1),
            }
        )
    if not info:
        raise ValueError("No selected residue has both phi and psi (termini have only one).")

    phi_m = np.round(np.stack(cols_phi, axis=1), 1)
    psi_m = np.round(np.stack(cols_psi, axis=1), 1)

    summary = {}
    for c in (*CLASSES, "all"):
        cols = [k for k, r in enumerate(info) if c == "all" or r["class"] == c]
        if not cols:
            summary[c] = None
            continue
        n = len(cols) * len(frame_numbers)
        fav = sum(info[k]["pct_favoured"] for k in cols) * len(frame_numbers) / 100
        alw = sum(info[k]["pct_allowed"] for k in cols) * len(frame_numbers) / 100
        summary[c] = {
            "n_residues": len(cols),
            "pct_favoured": round(100 * fav / n, 1),
            "pct_allowed": round(100 * alw / n, 1),
        }

    return {
        "residues": info,
        "frame_numbers": frame_numbers,
        "phi": phi_m.tolist(),
        "psi": psi_m.tolist(),
        "grid_deg": GRID_DEG,
        "backgrounds": {c: ["".join(map(str, row.tolist())) for row in _LEVELS[c][0]] for c in CLASSES},
        "summary": summary,
        "n_frames": len(frame_numbers),
    }
