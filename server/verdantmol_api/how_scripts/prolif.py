#!/usr/bin/env python3
"""VerdantMol · Interaction Map: how the ProLIF interaction fingerprint is computed.

Science: for every frame, ProLIF checks each ligand–residue pair for geometric
interaction patterns (H-bonds, ionic, π-stacking, hydrophobic, …) and records
which are present. Averaging over frames gives how often each one occurs.

Requirements:  pip install prolif==2.2.3 MDAnalysis matplotlib
Example:
    python prolif.py --topology nowat_noCa.pdb \\
        --trajectory I9R6-NATHAN_bennop-RND5870_4.filtered.dcd --ligand BEN --html map.html
"""

# Packages and functions: MDAnalysis: Universe, AtomGroup.guess_bonds, Universe.load_new,
# transformations.unwrap · prolif: Fingerprint.run, Fingerprint.to_dataframe, Molecule.from_mda,
# plotting.network.LigNetwork.from_fingerprint, Fingerprint.plot_barcode

# VerdantMol pins ProLIF 2.2.3. How each interaction is defined (distance and angle cutoffs):
# https://prolif.readthedocs.io/en/v2.2.3/source/modules/interaction-fingerprint.html#module-prolif.interactions.interactions

import argparse
import json
import warnings

import MDAnalysis as mda
import prolif as plf
from MDAnalysis import transformations as trans
from prolif.plotting.network import LigNetwork

PROLIF_VERSION = "2.2.3"  # the version the app uses; other versions may define interactions differently


def parse_args():
    """Read the command-line options.

    Returns:
        argparse.Namespace: the options. ``ligand`` is a residue name;
            ``stride``, ``first`` and ``last`` pick frames (``last`` exclusive, None
            = to the end); ``threshold`` is the minimum frequency (0-1) to report;
            ``topology``, ``trajectory``, ``html``, ``png`` and ``json`` are paths.
    """
    p = argparse.ArgumentParser(description="Ligand-protein interaction fingerprint with ProLIF.")
    p.add_argument("--topology", required=True, help="Structure file (PDB) with hydrogens.")
    p.add_argument("--trajectory", help="Trajectory (DCD); without it only the PDB frame is used.")
    p.add_argument("--ligand", default="LIG", help="Ligand residue name.")
    p.add_argument("--stride", type=int, default=1, help="Use every Nth frame.")
    p.add_argument("--first", type=int, default=0, help="First frame.")
    p.add_argument("--last", type=int, help="Last frame (exclusive; default all).")
    p.add_argument("--threshold", type=float, default=0.3, help="Minimum frequency to report (0-1).")
    p.add_argument("--html", help="Save the interactive ligand network map to this HTML file.")
    p.add_argument("--png", help="Save the per-frame barcode plot to this PNG file.")
    p.add_argument("--json", help="Write the frequency table to this JSON file.")
    return p.parse_args()


def main():
    """Fingerprint the ligand-protein interactions in every frame and report how often each occurs.

    Prints each (residue, interaction type) present in at least ``--threshold``
    of the frames; optionally saves the network map (HTML), barcode plot (PNG)
    and the frequency table (JSON).

    Returns:
        None.
    """
    args = parse_args()
    warnings.filterwarnings("ignore")
    if plf.__version__ != PROLIF_VERSION:
        print(f"Note: ProLIF {plf.__version__} installed; the app uses {PROLIF_VERSION}.")

    # Step 1: the system. RDKit needs elements; some PDBs leave that column empty.
    u = mda.Universe(args.topology)
    if not hasattr(u.atoms, "elements"):
        u.guess_TopologyAttrs(to_guess=["elements"])

    # ProLIF needs bonds. Guess them on the PDB, where no residue is split by
    # the periodic box, then swap in the trajectory coordinates.
    u.select_atoms(f"protein or resname {args.ligand}").guess_bonds()
    u.delete_bonds([b for b in u.bonds if b[0].element == "H" and b[1].element == "H"])  # clashing H pairs
    if args.trajectory:
        u.load_new(args.trajectory)
        # Re-join molecules split by the box edge, centre the protein, and move the
        # ligand to its periodic image nearest the protein.
        u.trajectory.add_transformations(
            trans.unwrap(u.select_atoms(f"protein or resname {args.ligand}")),
            trans.center_in_box(u.select_atoms("protein")),
            trans.wrap(u.select_atoms(f"resname {args.ligand}"), compound="residues"),
        )
    lig, prot = u.select_atoms(f"resname {args.ligand}"), u.select_atoms("protein")

    # Step 2: one row per frame, one True/False column per (ligand, residue, interaction).
    fp = plf.Fingerprint()
    fp.run(u.trajectory[args.first : args.last : args.stride], lig, prot, progress=False, n_jobs=1)
    df = fp.to_dataframe()

    # Step 3: the mean of a True/False column is the fraction of frames it is True.
    freq = df.mean().sort_values(ascending=False)
    rows = [
        {"residue": str(res), "interaction": kind, "frequency": round(float(v), 3)}
        for (_, res, kind), v in freq.items()
        if v >= args.threshold
    ]
    print(f"{len(df)} frames; interactions present in ≥ {args.threshold:.0%} of them:")
    for r in rows:
        print(f"  {r['residue']:10s} {r['interaction']:14s} {r['frequency']:.2f}")

    # Step 4: save. The HTML map is a 2D ligand drawing with residues linked by interaction type.
    if args.html:
        net = LigNetwork.from_fingerprint(fp, plf.Molecule.from_mda(lig), threshold=args.threshold)
        net.save(args.html)
    if args.png:
        import matplotlib

        matplotlib.use("Agg")  # draw to files only, no window needed
        fp.plot_barcode().figure.savefig(args.png, bbox_inches="tight")
    if args.json:
        with open(args.json, "w") as fh:
            json.dump({"n_frames": len(df), "rows": rows}, fh)


if __name__ == "__main__":
    main()
