#!/usr/bin/env python3
"""VerdantMol · Clustering: how the Clustering tool groups similar frames.

Science: frames with similar shapes are grouped. PCA first squeezes the many
coordinates into the 2 directions of largest motion; clustering happens there.

Requirements:  pip install mdtraj numpy scipy
Example:
    python cluster.py --topology nowat_noCa.pdb \\
        --trajectory I9R6-NATHAN_bennop-RND5870_4.filtered.dcd --clusters 5 --method kmeans
"""

# Packages and functions: mdtraj: load, Trajectory.superpose · numpy: linalg.svd (PCA) · scipy:
# cluster.vq.kmeans2, cluster.hierarchy.linkage (Ward) + fcluster

import argparse
import csv
import json

import mdtraj as md
import numpy as np
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.cluster.vq import kmeans2


def parse_args():
    """Read the command-line options.

    Returns:
        argparse.Namespace: the options. ``clusters`` is how many groups to make,
            ``method`` "kmeans" or "hierarchical", ``on`` which atoms to cluster on
            ("alignment", "ligand" or "resids"), ``seed`` the k-means random seed,
            ``stride`` a frame step; ``topology``, ``trajectory``, ``csv`` and
            ``json`` are file paths.
    """
    p = argparse.ArgumentParser(description="PCA + k-means / hierarchical clustering of trajectory frames.")
    p.add_argument("--topology", required=True, help="Topology file (PDB).")
    p.add_argument("--trajectory", required=True, help="Trajectory file (DCD, XTC, ...).")
    p.add_argument("--clusters", type=int, default=5, help="Number of clusters, 2-20 (default 5).")
    p.add_argument("--method", choices=["kmeans", "hierarchical"], default="kmeans")
    p.add_argument("--no-align", action="store_true", help="Skip superposing frames on frame 0 (Cα).")
    p.add_argument(
        "--on",
        choices=["alignment", "ligand", "resids"],
        default="alignment",
        help="Atoms whose coordinates are clustered (default the Cα/P alignment atoms).",
    )
    p.add_argument("--ligand", default="", help="Ligand residue name, for --on ligand.")
    p.add_argument("--resids", type=int, nargs="*", default=[], help="Residue numbers, for --on resids.")
    p.add_argument("--stride", type=int, default=1, help="Keep every Nth frame (default 1).")
    p.add_argument("--seed", type=int, default=0, help="Random seed for k-means (default 0).")
    p.add_argument("--csv", help="Write frame, cluster, PC1, PC2 to this CSV file.")
    p.add_argument("--json", help="Write all results to this JSON file.")
    return p.parse_args()


def image_near_protein(traj):
    """Bring every non-polymer residue back next to the protein, frame by frame.

    In a periodic box a molecule that leaves one side re-enters on the other.
    Each residue that is not protein or nucleic acid is shifted, whole, by whole
    box lengths to its copy (periodic image) nearest the macromolecule's centre.

    Args:
        traj (md.Trajectory): the loaded trajectory, coordinates in nm. It is
            changed in place.

    Returns:
        md.Trajectory: the same object, re-imaged. Returned untouched when the
            file stores no box (``unitcell_lengths`` is None).
    """
    if traj.unitcell_lengths is None:
        return traj
    top = traj.topology

    # The macromolecule's centre in every frame, shape (frames, 3), in nm.
    macro = np.array([a.index for a in top.atoms if a.residue.is_protein or a.residue.is_nucleic])
    centre = traj.xyz[:, macro].mean(axis=1)
    box = traj.unitcell_lengths

    # round(offset / box) counts how many whole boxes away a residue sits;
    # subtracting that many box lengths brings it to the nearest copy.
    for res in top.residues:
        if res.is_protein or res.is_nucleic:
            continue
        idx = [a.index for a in res.atoms]
        shift = box * np.round((traj.xyz[:, idx].mean(axis=1) - centre) / box)
        traj.xyz[:, idx] -= shift[:, None, :]
    return traj


def main():
    """Group the trajectory frames into clusters of similar structure.

    Prints the variance captured by PC1 and PC2 and, per cluster, its size and
    representative frame. Optionally writes frame / cluster / PC1 / PC2 (Å) to
    CSV and the cluster summary to JSON.

    Returns:
        None.
    """
    args = parse_args()
    stride = max(1, args.stride)
    traj = image_near_protein(md.load(args.trajectory, top=args.topology, stride=stride))
    top = traj.topology

    # Step 1: alignment atoms, one per residue (Cα, or P for nucleic acids).
    align = top.select("protein and name CA")
    if align.size == 0:
        align = top.select("name P")

    # Step 2: the atoms to cluster on. Ligand / residue groups use heavy atoms,
    # still after aligning on the protein, so pocket motion counts.
    if args.on == "ligand":
        feats = np.array(
            [a.index for a in top.atoms if a.residue.name == args.ligand and a.element.symbol != "H"]
        )
    elif args.on == "resids":
        feats = np.array(
            [
                a.index
                for a in top.atoms
                if a.residue.resSeq in set(args.resids) and not a.residue.is_water and a.element.symbol != "H"
            ]
        )
    else:
        feats = align

    # Step 3: remove tumbling: superpose every frame on the first (in place).
    if not args.no_align:
        traj.superpose(traj, 0, atom_indices=align)

    # Step 4: PCA. Each frame becomes one long row (x1, y1, z1, x2, ...); SVD of
    # the centred matrix gives the principal axes and the variance along each.
    x = traj.xyz[:, feats].reshape(traj.n_frames, -1).astype(float)
    centred = x - x.mean(axis=0)
    u, s, _ = np.linalg.svd(centred, full_matrices=False)
    variance = s**2 / (s**2).sum()
    scores = u[:, :2] * s[:2]  # each frame's position along PC1 and PC2, in nm
    print(f"PC1 explains {100 * variance[0]:.1f}% of the motion, PC2 {100 * variance[1]:.1f}%")

    # Step 5: cluster in PCA space. K-means: move k centres until each is the
    # mean of its points. Ward: merge the two groups that add least variance.
    if args.method == "hierarchical":
        labels = fcluster(linkage(scores, method="ward"), args.clusters, criterion="maxclust") - 1
    else:
        _, labels = kmeans2(scores, args.clusters, minit="++", seed=args.seed)

    # Step 6: the representative of each cluster is the frame closest to its centre.
    clusters = []
    for c in sorted(set(labels.tolist())):
        members = np.where(labels == c)[0]
        centre = scores[members].mean(axis=0)
        rep = members[np.argmin(((scores[members] - centre) ** 2).sum(axis=1))]
        clusters.append({"population": int(members.size), "representative": int(rep * stride)})
        print(f"Cluster {len(clusters)}: {members.size} frames, representative frame {rep * stride}")

    # Step 7: save. Clusters are numbered from 1 and PC scores converted to Å.
    frames = np.arange(traj.n_frames) * stride
    if args.csv:
        with open(args.csv, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["frame", "cluster", "pc1_A", "pc2_A"])
            w.writerows(zip(frames, labels + 1, scores[:, 0] * 10, scores[:, 1] * 10, strict=True))
    if args.json:
        with open(args.json, "w") as fh:
            json.dump(
                {"pc_variance": [round(100 * float(v), 1) for v in variance[:2]], "clusters": clusters}, fh
            )


if __name__ == "__main__":
    main()
