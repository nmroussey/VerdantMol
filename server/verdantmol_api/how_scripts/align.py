#!/usr/bin/env python3
"""VerdantMol · Align structure: how the Viewer superposes a second structure.

Science: PyMOL 'align' pairs residues by sequence, 'super' by structure only, and
'cealign' (Combinatorial Extension) for distant homologues; each reports RMSD after fitting.

Requirements:  pip install mdtraj pymol-open-source-whl
Example:
    python align.py --topology nowat_noCa.pdb --trajectory I9R6-NATHAN_bennop-RND5870_4.filtered.dcd --target other.pdb --out aligned.pdb
"""

# Packages and functions: mdtraj: load, Trajectory.superpose, save_pdb · pymol: cmd.load, cmd.align,
# cmd.super, cmd.cealign, cmd.remove, cmd.save

import argparse
import json
import os
import tempfile

import mdtraj as md
from pymol import cmd

SOLVENT = "water or resname NA CL K SOD CLA POT"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--topology", required=True, help="PDB file of the loaded system.")
    p.add_argument("--trajectory", help="Trajectory; frame 0 is the reference (as in the Viewer).")
    p.add_argument("--target", required=True, help="Structure to move onto the reference.")
    p.add_argument("--method", default="align", choices=["align", "super", "cealign"])
    p.add_argument("--out", default="aligned.pdb", help="Where to save the moved structure.")
    p.add_argument("--json", help="Also write RMSD and atom count here.")
    args = p.parse_args()

    # Step 1: the reference is frame 0 without solvent, as the Viewer shows it.
    ref = md.load(args.topology)
    traj = md.load(args.trajectory, top=ref)[0] if args.trajectory else ref
    traj = traj.atom_slice(ref.topology.select(f"not ({SOLVENT})"))
    fd, path = tempfile.mkstemp(suffix=".pdb")
    os.close(fd)
    traj.save_pdb(path)
    cmd.load(path, "ref")
    os.unlink(path)
    cmd.load(args.target, "target")
    cmd.remove("target and (solvent or inorganic)")

    # Step 2: fit. align/super refine by rejecting outliers, so RMSD covers the kept atoms.
    if args.method == "cealign":
        r = cmd.cealign("ref and polymer and name CA", "target and polymer and name CA")
        rmsd, n = float(r["RMSD"]), int(r["alignment_length"])
    else:
        r = (cmd.align if args.method == "align" else cmd.super)("target and polymer", "ref and polymer")
        rmsd, n = float(r[0]), int(r[1])
    print(f"PyMOL {args.method}: RMSD {rmsd:.3f} Å over {n} atoms")
    cmd.save(args.out, "target")
    if args.json:
        with open(args.json, "w") as fh:
            json.dump({"rmsd": round(rmsd, 3), "n_atoms": n}, fh)


if __name__ == "__main__":
    main()
