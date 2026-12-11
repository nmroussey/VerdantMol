"""Interaction Map: ProLIF interaction fingerprint between the ligand and the
protein over a trajectory, as a ligand network (HTML) or a barcode plot (PNG)."""

from __future__ import annotations

import base64
import io
import os
import tempfile
import warnings

STANDARD_PROTEIN = "protein"


def _universe(pdb_path: str, dcd_path: str | None, ligand: str):
    import MDAnalysis as mda
    from MDAnalysis import transformations as trans

    u = mda.Universe(pdb_path)
    if u.select_atoms(f"resname {ligand}").n_atoms == 0:
        raise ValueError(f"No ligand residue named '{ligand}'.")
    # Bonds are guessed on the PDB, where every residue is whole; guessing on a
    # periodic-wrapped trajectory frame would split residues across the box.
    u.select_atoms(f"{STANDARD_PROTEIN} or resname {ligand}").guess_bonds()
    if dcd_path:
        u.load_new(dcd_path)
        if u.trajectory.ts.dimensions is not None:
            whole = u.select_atoms(f"{STANDARD_PROTEIN} or resname {ligand}")
            u.trajectory.add_transformations(trans.unwrap(whole))
    return u


def interaction_fingerprint(
    pdb_path: str,
    dcd_path: str | None,
    *,
    ligand: str = "LIG",
    stride: int = 1,
    first: int = 0,
    last: int | None = None,
    threshold: float = 0.3,
    job: str = "map",
) -> dict:
    import prolif as plf
    from prolif.plotting.network import LigNetwork

    warnings.filterwarnings("ignore", module="MDAnalysis")
    u = _universe(pdb_path, dcd_path, ligand)
    lig = u.select_atoms(f"resname {ligand}")
    prot = u.select_atoms(STANDARD_PROTEIN)
    frames = u.trajectory[first : last if last is not None else None : max(1, stride)]
    fp = plf.Fingerprint()
    fp.run(frames, lig, prot, progress=False, n_jobs=1)
    df = fp.to_dataframe()
    freq = df.mean()
    rows = [
        {"residue": str(res), "interaction": kind, "frequency": round(float(v), 3)}
        for (_, res, kind), v in freq.sort_values(ascending=False).items()
        if v >= threshold
    ]
    out: dict = {"n_frames": len(df), "threshold": threshold, "rows": rows, "html": None, "png": None}
    if job == "map":
        net = LigNetwork.from_fingerprint(
            fp, plf.Molecule.from_mda(lig), kind="aggregate", threshold=threshold
        )
        fd, path = tempfile.mkstemp(suffix=".html")
        os.close(fd)
        try:
            net.save(path)
            with open(path, encoding="utf-8") as fh:
                out["html"] = fh.read()
        finally:
            os.unlink(path)
    else:
        import matplotlib

        matplotlib.use("Agg")
        ax = fp.plot_barcode(figsize=(9, max(4, 0.35 * df.shape[1])), dpi=120)
        buf = io.BytesIO()
        ax.figure.savefig(buf, format="png", bbox_inches="tight")
        import matplotlib.pyplot as plt

        plt.close(ax.figure)
        out["png"] = base64.b64encode(buf.getvalue()).decode()
    return out
