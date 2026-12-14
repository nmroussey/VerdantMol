#!/usr/bin/env python3
"""VerdantMol · Volumetric density: how the Viewer's Density panel builds its map.

Science: count how often each 1 Å box (voxel) around the protein holds an atom of a
group (water oxygens, ligand). Places visited in most frames are ordered water or a
stable binding pose; the map is smoothed with a 1 Å Gaussian and scaled to peak 1.

Requirements:  pip install mdtraj numpy scipy
Example:
    python volmap.py --topology nowat_noCa.pdb \\
        --trajectory I9R6-NATHAN_bennop-RND5870_4.filtered.dcd --target water --cube water.cube
"""

# Packages and functions: mdtraj: load, Topology.select, Trajectory.superpose · numpy: floor, unique
# · scipy: ndimage.gaussian_filter

import argparse
import json

import mdtraj as md
import numpy as np
from scipy.ndimage import gaussian_filter

# MDTraj selection for water and common ions; the grid is built around everything else.
SOLVENT = "water or resname NA CL K SOD CLA POT"


def parse_args():
    """Read the command-line options.

    Returns:
        argparse.Namespace: the options. ``target`` is "water", "ligand" or
            "custom" (with ``ligand`` a residue name and ``selection`` an MDTraj
            selection); ``voxel`` is the grid spacing in Å; ``stride`` a frame
            step; ``topology``, ``trajectory``, ``cube`` and ``json`` are paths.
    """
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--topology", required=True, help="PDB file of the system.")
    p.add_argument("--trajectory", required=True, help="DCD (or any MDTraj format) trajectory.")
    p.add_argument("--target", default="water", choices=["water", "ligand", "custom"])
    p.add_argument("--ligand", default="LIG", help="Ligand residue name (for --target ligand).")
    p.add_argument("--selection", default="", help="MDTraj selection (for --target custom).")
    p.add_argument("--voxel", type=float, default=1.0, help="Voxel edge in Å.")
    p.add_argument("--stride", type=int, default=5, help="Use every Nth frame.")
    p.add_argument("--cube", default="volmap.cube", help="Output Gaussian cube file (opens in PyMOL, VMD).")
    p.add_argument("--json", help="Also write a small JSON summary here.")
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
    """Build an occupancy map of the chosen atoms and save it as a Gaussian cube file.

    Prints the peak occupancy (fraction of frames, 0-1) and writes the smoothed,
    peak-scaled map to ``--cube``; ``--json`` saves a small summary.

    Returns:
        None.
    """
    args = parse_args()

    # Re-image first, then keep every Nth frame.
    ref = md.load(args.topology)
    traj = image_near_protein(md.load(args.trajectory, top=ref))[:: args.stride]

    # Step 1: superpose every frame on the first by the backbone, so the box stays put.
    traj.superpose(traj, 0, atom_indices=traj.topology.select("backbone"))
    sel = {"water": "water and element O", "ligand": f"resname {args.ligand}"}.get(
        args.target, args.selection
    )
    xyz = traj.xyz[:, traj.topology.select(sel)] * 10  # nm to Å

    # Step 2: a grid around the solute in frame 0, padded by 5 Å.
    solute = traj.xyz[0, traj.topology.select(f"not ({SOLVENT})")] * 10
    lo, hi = solute.min(0) - 5, solute.max(0) + 5
    shape = np.ceil((hi - lo) / args.voxel).astype(int)
    grid = np.zeros(shape)

    # Step 3: per frame, mark each voxel that holds at least one atom (occupancy, not count).
    # Code: floor((x - corner) / voxel) is an atom's voxel; np.unique counts each voxel once.
    for frame in xyz:
        cell = np.floor((frame - lo) / args.voxel).astype(int)
        inside = np.all((cell >= 0) & (cell < shape), axis=1)
        grid[tuple(np.unique(cell[inside], axis=0).T)] += 1
    grid /= traj.n_frames
    peak = float(grid.max())
    print(f"{sel}: {traj.n_frames} frames, peak occupancy {peak:.2f}")

    # Step 4: smooth (one atom fills one voxel) and scale to peak 1.
    grid = gaussian_filter(grid, sigma=1.0 / args.voxel)
    grid /= grid.max() or 1.0

    # Step 5: Gaussian cube format uses bohr: header, axes, one dummy atom, then values (z fastest).
    bohr = 1 / 0.529177
    o = lo * bohr
    lines = ["VerdantMol volmap", sel, f"1 {o[0]:.4f} {o[1]:.4f} {o[2]:.4f}"]
    for k in range(3):
        step = [0.0, 0.0, 0.0]
        step[k] = args.voxel * bohr
        lines.append(f"{shape[k]} {step[0]:.5f} {step[1]:.5f} {step[2]:.5f}")
    lines.append(f"1 0.0 {o[0]:.4f} {o[1]:.4f} {o[2]:.4f}")

    # The values, six per line as the format expects.
    flat = grid.reshape(-1)
    lines += [" ".join(f"{x:.4f}" for x in flat[i : i + 6]) for i in range(0, flat.size, 6)]
    with open(args.cube, "w") as fh:
        fh.write("\n".join(lines) + "\n")
    print(f"Wrote {args.cube}")

    if args.json:
        with open(args.json, "w") as fh:
            json.dump({"selection": sel, "n_frames": traj.n_frames, "peak_occupancy": round(peak, 3)}, fh)


if __name__ == "__main__":
    main()
