#!/usr/bin/env python3
"""VerdantMol · Master summary: how one PDF gathers many analyses, step by step.

The app runs each ticked tool in turn, draws its charts with Matplotlib and
puts them in one PDF, one section per tool. This script does the same for two
tools (RMSF and radius of gyration) so the whole recipe fits on one screen.

Requirements:  pip install mdtraj numpy matplotlib
Example:
    python summary.py --topology nowat_noCa.pdb --trajectory traj.dcd --out my_summary --csv --png
"""

# Packages and functions: mdtraj: load, superpose, compute_rg · numpy: mean, sqrt
# matplotlib: Figure, savefig, backends.backend_pdf.PdfPages (one page per savefig)

import argparse
import csv
import json
from datetime import datetime
from pathlib import Path

import mdtraj as md
import numpy as np
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure

NM_TO_A = 10.0  # MDTraj works in nanometres; we report ångström
GREEN, CYAN = "#228B22", "#0193A6"  # chart line colours


def parse_args():
    """Read the command-line options.

    Returns:
        argparse.Namespace: the options. ``out`` is the output folder (None = a
            dated name); ``csv`` and ``png`` are flags; ``stride`` is a frame
            step; ``topology``, ``trajectory`` and ``json`` are file paths.
    """
    p = argparse.ArgumentParser(description="A small master summary: RMSF and Rg in one PDF.")
    p.add_argument("--topology", required=True, help="Topology file (PDB).")
    p.add_argument("--trajectory", required=True, help="Trajectory file (DCD, XTC, ...).")
    p.add_argument("--stride", type=int, default=1, help="Keep every Nth frame (default 1).")
    p.add_argument("--out", help="Output folder (default: VerdantMol_summary_<date>_<time>).")
    p.add_argument("--csv", action="store_true", help="Also save each table as CSV in <out>/csv/.")
    p.add_argument("--png", action="store_true", help="Also save each chart as PNG in <out>/png/.")
    p.add_argument("--json", help="Write the numbers to this JSON file.")
    return p.parse_args()


def rmsf_analysis(traj):
    """Per-residue RMSF of the Cα (or P) atoms, after superposing on the first frame.

    Args:
        traj (md.Trajectory): the trajectory, coordinates in nm. It is superposed
            in place.

    Returns:
        tuple[dict, dict, dict]: ``values`` ({"rmsf": [Å per residue]}),
            ``charts`` (name -> matplotlib Figure) and ``tables`` (name -> list of
            CSV rows, header first).
    """
    top = traj.topology
    atoms = top.select("protein and name CA")
    if atoms.size == 0:
        atoms = top.select("name P")

    # RMSF = sqrt(mean over frames of the squared distance from the average position).
    xyz = traj.superpose(traj, 0, atom_indices=atoms).xyz[:, atoms]
    rmsf = np.sqrt(((xyz - xyz.mean(axis=0)) ** 2).sum(axis=2).mean(axis=0)) * NM_TO_A
    resids = [top.atom(int(a)).residue.resSeq for a in atoms]

    # Figure (not pyplot) builds a chart without opening any window.
    fig = Figure(figsize=(8, 3.4), layout="constrained")
    ax = fig.add_subplot()
    ax.plot(resids, rmsf, color=CYAN)
    ax.set(title="RMSF per residue", xlabel="Residue number", ylabel="RMSF (Å)")
    table = [["resid", "rmsf_A"], *zip(resids, rmsf.tolist(), strict=True)]
    return {"rmsf": rmsf.tolist()}, {"rmsf_per_residue": fig}, {"rmsf": table}


def rg_analysis(traj, frames):
    """Mass-weighted radius of gyration of the macromolecule in every frame.

    Args:
        traj (md.Trajectory): the trajectory, coordinates in nm.
        frames (np.ndarray): original frame numbers, shape (frames,), for the x axis.

    Returns:
        tuple[dict, dict, dict]: ``values`` ({"rg_weighted": [Å per frame]}),
            ``charts`` (name -> matplotlib Figure) and ``tables`` (name -> list of
            CSV rows, header first).
    """
    macro = [a.index for a in traj.topology.atoms if a.residue.is_protein or a.residue.is_nucleic]
    part = traj.atom_slice(macro)
    masses = np.array([a.element.mass for a in part.topology.atoms])
    rg = md.compute_rg(part, masses=masses) * NM_TO_A

    fig = Figure(figsize=(8, 3.4), layout="constrained")
    ax = fig.add_subplot()
    ax.plot(frames, rg, color=GREEN)
    ax.set(title="Macromolecule Rg — mass-weighted", xlabel="Frame", ylabel="Rg (Å)")
    table = [["frame", "rg_weighted_A"], *zip(frames.tolist(), rg.tolist(), strict=True)]
    return {"rg_weighted": rg.tolist()}, {"macro_rg_weighted": fig}, {"rg": table}


def title_page(text):
    """Make a PDF page that is only a heading, to start each tool's section.

    Args:
        text (str): the heading; a second line may carry an error message.

    Returns:
        Figure: an A4 portrait page (8.27 x 11.69 inches) with the heading at the top.
    """
    fig = Figure(figsize=(8.27, 11.69))  # A4 in inches
    fig.text(0.07, 0.93, text, fontsize=16, fontweight="bold", va="top")
    return fig


def main():
    """Run RMSF and Rg, then gather their charts into one PDF (plus optional CSV / PNG).

    Writes ``<out>/<out>.pdf`` and, with ``--csv`` / ``--png``, one subfolder per
    analysis under ``<out>/csv`` and ``<out>/png``. ``--json`` saves the numbers.

    Returns:
        None.

    Note:
        A failing analysis does not stop the others; its PDF heading shows the error.
    """
    args = parse_args()
    out = Path(args.out or f"VerdantMol_summary_{datetime.now():%Y-%m-%d_%H%M%S}")
    out.mkdir(parents=True, exist_ok=True)

    # Step 1: load once, share between the analyses.
    traj = md.load(args.trajectory, top=args.topology, stride=max(1, args.stride))
    frames = np.arange(traj.n_frames) * max(1, args.stride)  # original frame numbers

    # Step 2: run each analysis; one failure must not stop the others.
    # Code: each lambda delays the call until the try block below runs it.
    sections, numbers = [], {}
    for n, (label, run) in enumerate(
        [("RMSF", lambda: rmsf_analysis(traj)), ("Radius of Gyration", lambda: rg_analysis(traj, frames))], 1
    ):
        try:
            values, charts, tables = run()
            numbers[label] = values
            sections.append((n, label, charts, tables, None))
        except Exception as exc:  # the PDF says what went wrong instead
            sections.append((n, label, {}, {}, str(exc)))

    # Step 3: optional CSV / PNG files, one numbered subfolder per analysis (e.g. 01_rmsf).
    for n, label, charts, tables, _ in sections:
        sub = f"{n:02d}_{label.lower().replace(' ', '_')}"
        if args.csv:
            for name, rows in tables.items():
                (out / "csv" / sub).mkdir(parents=True, exist_ok=True)
                with open(out / "csv" / sub / f"{name}.csv", "w", newline="") as fh:
                    csv.writer(fh).writerows(rows)
        if args.png:
            for name, fig in charts.items():
                (out / "png" / sub).mkdir(parents=True, exist_ok=True)
                fig.savefig(out / "png" / sub / f"{name}.png", dpi=200)

    # Step 4: the PDF, a heading page then the charts for each tool.
    # Code: every pdf.savefig(fig) call adds one page.
    pdf_path = out / f"{out.name}.pdf"
    with PdfPages(pdf_path) as pdf:
        for n, label, charts, _, error in sections:
            pdf.savefig(title_page(f"{n}. {label}" + (f"\nFailed: {error}" if error else "")))
            for fig in charts.values():
                pdf.savefig(fig)
    print(f"Wrote {pdf_path}")

    # Step 5: save the numbers, if asked.
    if args.json:
        with open(args.json, "w") as fh:
            json.dump({"pdf": str(pdf_path), **numbers}, fh)


if __name__ == "__main__":
    main()
