"""Conformational clustering: PCA of aligned coordinates, then k-means or
hierarchical (Ward) clustering in the 2-D PCA space."""

from __future__ import annotations

import mdtraj as md
import numpy as np
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.cluster.vq import kmeans2

from verdantmol_api.science.stability import image_near_macro

_SOLVENT = {"HOH", "WAT", "SOL", "TIP3", "TIP3P", "TIP4P", "SPC", "T3P", "H2O"}


def alignment_atoms(top: md.Topology) -> tuple[np.ndarray, str]:
    """Atoms to superpose on: protein C-alpha, else nucleic P.

    Returns the indices and a label ('CA' or 'P'). Raises ValueError when
    the system has neither.
    """
    ca = top.select("protein and name CA")
    if ca.size:
        return ca, "CA"
    p = top.select("name P")
    if p.size:
        return p, "P"
    raise ValueError("No Cα or P atoms to cluster on.")


def feature_atoms(top: md.Topology, on: str, ligand: str, resids: list[int], align: np.ndarray) -> np.ndarray:
    """Atoms whose coordinates are clustered.

    'ligand' uses the ligand's heavy atoms, 'resids' the heavy atoms of the
    listed residues, anything else the alignment atoms.
    """
    if on == "ligand":
        idx = np.array([a.index for a in top.atoms if a.residue.name == ligand and a.element.symbol != "H"])
        if idx.size == 0:
            raise ValueError(f"No ligand residue named '{ligand}'.")
        return idx
    if on == "resids":
        wanted = set(resids)
        idx = np.array(
            [
                a.index
                for a in top.atoms
                if a.residue.resSeq in wanted and a.residue.name not in _SOLVENT and a.element.symbol != "H"
            ]
        )
        if idx.size == 0:
            raise ValueError("The residue group matches no atoms.")
        return idx
    return align


def pca_2d(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Project rows of x on the first two principal components.
    Returns (frames x 2 scores, explained-variance fractions of PC1 and PC2)."""
    centred = x - x.mean(axis=0)
    u, s, _ = np.linalg.svd(centred, full_matrices=False)
    variance = s**2 / (s**2).sum()
    return u[:, :2] * s[:2], variance[:2]


def cluster(
    pdb_path: str,
    dcd_path: str,
    *,
    n_clusters: int = 5,
    method: str = "kmeans",
    align: bool = True,
    on: str = "alignment",
    ligand: str = "",
    resids: list[int] | None = None,
    stride: int = 1,
    seed: int = 0,
) -> dict:
    """Cluster the frames of a trajectory in 2-D PCA space.

    Frames are unwrapped, optionally superposed on frame 0, reduced to two
    principal components, then grouped by k-means or Ward clustering. Frame
    numbers in the result are original (unstrided) frame indices.

    Returns the PCA scores in Å, per-frame labels (1-based) and, per
    cluster, its population, member frames and a representative frame (the
    member closest to the cluster's centroid).
    """
    if not 2 <= n_clusters <= 20:
        raise ValueError("Clusters must be between 2 and 20.")
    stride = max(1, stride)
    traj = image_near_macro(md.load(dcd_path, top=pdb_path, stride=stride))
    top = traj.topology
    align_idx, kind = alignment_atoms(top)
    feats = feature_atoms(top, on, ligand, resids or [], align_idx)
    if align:
        traj.superpose(traj, 0, atom_indices=align_idx)
    if traj.n_frames < n_clusters:
        raise ValueError(f"Only {traj.n_frames} frames for {n_clusters} clusters.")

    # One row per frame: the flattened x, y, z of every feature atom.
    x = traj.xyz[:, feats].reshape(traj.n_frames, -1).astype(float)
    scores, variance = pca_2d(x)
    if method == "hierarchical":
        labels = fcluster(linkage(scores, method="ward"), n_clusters, criterion="maxclust") - 1
    else:
        _, labels = kmeans2(scores, n_clusters, minit="++", seed=seed)

    rows = []
    for c in range(int(labels.max()) + 1):
        members = np.where(labels == c)[0]
        if members.size == 0:
            continue
        centroid = scores[members].mean(axis=0)
        rep = members[np.argmin(((scores[members] - centroid) ** 2).sum(axis=1))]
        rows.append(
            {
                "cluster": len(rows) + 1,
                "population": int(members.size),
                "representative": int(rep * stride),
                "frames": (members * stride).tolist(),
            }
        )

    # k-means can leave a cluster empty: renumber the labels that are used as 1, 2, 3, ...
    remap = {old: k for k, old in enumerate(sorted({int(v) for v in labels}))}
    residues = list(
        dict.fromkeys(f"{top.atom(int(a)).residue.name}{top.atom(int(a)).residue.resSeq}" for a in feats)
    )
    return {
        "pc_variance": [round(100 * float(v), 1) for v in variance],
        "pc1": np.round(scores[:, 0] * 10, 3).tolist(),  # nm -> Å
        "pc2": np.round(scores[:, 1] * 10, 3).tolist(),
        "labels": [remap[int(v)] + 1 for v in labels],
        "frames": (np.arange(traj.n_frames) * stride).tolist(),
        "clusters": rows,
        "n_residues": len(residues),
        "residues_preview": residues[:8],
        "align_atoms": kind,
    }


def export_frames(pdb_path: str, dcd_path: str, frames: list[int], out_path: str) -> None:
    """Write the given original frame numbers to a PDB (one model) or DCD."""
    if not frames:
        raise ValueError("No frames to export.")
    traj = image_near_macro(md.load(dcd_path, top=pdb_path))
    traj[sorted(set(frames))].save(out_path)


def rmsd_to_center(pdb_path: str, dcd_path: str | None, frames: list[int], centers: list[int]) -> list[float]:
    """Fitted Cα (or P) RMSD in Å of each frame to its own cluster's
    representative frame: how tightly each cluster packs around its centre."""
    if len(frames) != len(centers):
        raise ValueError("Each frame needs its cluster centre.")
    ref = md.load(pdb_path)
    traj = md.load(dcd_path, top=ref) if dcd_path else ref
    atoms, _ = alignment_atoms(ref.topology)
    out = [0.0] * len(frames)
    for c in sorted(set(centers)):
        idx = [i for i, cc in enumerate(centers) if cc == c]
        # md.rmsd superposes each frame on the centre before measuring; nm to Å.
        values = md.rmsd(traj[[frames[i] for i in idx]], traj, frame=c, atom_indices=atoms) * 10
        for i, v in zip(idx, values, strict=True):
            out[i] = round(float(v), 4)
    return out
