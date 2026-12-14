"""Interaction Map: ProLIF interaction fingerprint between the ligand and the
protein over a trajectory, as a ligand network (HTML, or a static PNG for the
master summary) and/or a barcode plot (PNG).

Interaction definitions: ProLIF 2.2.3 docs (PROLIF_DOCS below)."""

from __future__ import annotations

import base64
import io
import os
import tempfile
import warnings

import numpy as np

STANDARD_PROTEIN = "protein"
PROLIF_VERSION = "2.2.3"  # pinned in pyproject.toml; keep the docs link in step
# How ProLIF defines each interaction (distance and angle cutoffs), for the pinned version.
PROLIF_DOCS_PAGE = "https://prolif.readthedocs.io/en/v2.2.3/source/modules/interaction-fingerprint.html"
PROLIF_DOCS = PROLIF_DOCS_PAGE + "#module-prolif.interactions.interactions"
JOBS = ("map", "plot", "both")


def _universe(pdb_path: str, dcd_path: str | None, ligand: str):
    """MDAnalysis universe of the run, ready for ProLIF.

    Elements and bonds are guessed from the PDB. With a trajectory, each frame
    is made whole, the protein centred and the ligand moved next to it.
    Raises ValueError when the ligand is not in the system.
    """
    import MDAnalysis as mda
    from MDAnalysis import transformations as trans

    u = mda.Universe(pdb_path)
    if not hasattr(u.atoms, "elements"):  # PDBs without an element column (RDKit needs elements)
        u.guess_TopologyAttrs(to_guess=["elements"])
    if u.select_atoms(f"resname {ligand}").n_atoms == 0:
        raise ValueError(f"No ligand residue named '{ligand}'.")
    # Bonds are guessed on the PDB, where every residue is whole; guessing on a
    # periodic-wrapped trajectory frame would split residues across the box.
    u.select_atoms(f"{STANDARD_PROTEIN} or resname {ligand}").guess_bonds()
    # Clashing hydrogens (closer than a bond length) get guessed as H–H bonds; drop them.
    u.delete_bonds([b for b in u.bonds if b[0].element == "H" and b[1].element == "H"])
    if dcd_path:
        u.load_new(dcd_path)
        if u.trajectory.ts.dimensions is not None:
            whole = u.select_atoms(f"{STANDARD_PROTEIN} or resname {ligand}")
            protein = u.select_atoms(STANDARD_PROTEIN)
            # Whole molecules, protein centred, ligand moved to its image nearest the protein.
            u.trajectory.add_transformations(
                trans.unwrap(whole),
                trans.center_in_box(protein),
                trans.wrap(u.select_atoms(f"resname {ligand}"), compound="residues"),
            )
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
    map_png: bool = False,
) -> dict:
    """``job`` picks the outputs: "map" (HTML network), "plot" (barcode PNG) or
    "both". ``map_png`` also draws the network as a static PNG (for PDFs).

    Frames ``first:last:stride`` are fingerprinted (0-based, ``last``
    exclusive). An interaction is listed when it is present in at least
    ``threshold`` of those frames. Returns the frequency rows and the
    requested outputs (HTML and PNGs as text, PNGs base64-encoded).

    ProLIF, MDAnalysis and matplotlib are imported here so the server
    starts without loading them."""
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
    # The fingerprint has one boolean column per (ligand, residue, interaction): its mean is the
    # fraction of frames.
    freq = df.mean()
    rows = [
        {"residue": str(res), "interaction": kind, "frequency": round(float(v), 3)}
        for (_, res, kind), v in freq.sort_values(ascending=False).items()
        if v >= threshold
    ]
    out: dict = {
        "n_frames": len(df),
        "threshold": threshold,
        "rows": rows,
        "html": None,
        "png": None,
        "map_png": None,
        "map_edges": [],
    }

    if job not in JOBS:
        raise ValueError(f"job must be one of {', '.join(JOBS)}.")
    out["prolif_version"] = plf.__version__
    if job in ("map", "both"):
        net = LigNetwork.from_fingerprint(
            fp, plf.Molecule.from_mda(lig), kind="aggregate", threshold=threshold
        )
        # One row per line on the map: which ligand atoms meet which residue, and how often.
        out["map_edges"] = [
            {
                "residue": str(res),
                "interaction": kind,
                "ligand_atoms": " ".join(str(a) for a in atoms),
                "frequency": round(float(row["weight"]), 3),
                "distance_ang": round(float(row["distance"]), 2),
            }
            for (_lig, res, kind, atoms), row in net.df.iterrows()
        ]
        if map_png:
            out["map_png"] = base64.b64encode(network_png(net)).decode()
        fd, path = tempfile.mkstemp(suffix=".html")
        os.close(fd)
        try:
            net.save(path)
            with open(path, encoding="utf-8") as fh:
                out["html"] = fh.read()
        finally:
            os.unlink(path)

    if job in ("plot", "both"):
        import matplotlib

        matplotlib.use("Agg")
        ax = fp.plot_barcode(figsize=(9, max(4, 0.35 * df.shape[1])), dpi=120)
        buf = io.BytesIO()
        ax.figure.savefig(buf, format="png", bbox_inches="tight")
        import matplotlib.pyplot as plt

        plt.close(ax.figure)
        out["png"] = base64.b64encode(buf.getvalue()).decode()
    return out


def network_png(net, dpi: int = 150) -> bytes:
    """Static drawing of a ProLIF ``LigNetwork`` (the HTML map arranges residues in
    the browser, so a PDF needs its own layout): the 2D ligand in the middle, the
    interacting residues around it, one dashed line per interaction, width and label
    = frequency, colours = ProLIF's own."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D

    mol, xy = net.mol, np.array(net.xyz[:, :2], dtype=float)
    xy[:, 1] *= -1  # the browser's y axis points down
    scale = float(net._multiplier) if hasattr(net, "_multiplier") else 35.0
    colors = net.COLORS
    df = net.df
    # Hide hydrogens unless they take part in an interaction; their count is added to the heavy
    # atom's label.
    interacting = {a for atoms in df.index.get_level_values("atoms") for a in atoms}
    hidden = {a.GetIdx() for a in mol.GetAtoms() if a.GetSymbol() == "H" and a.GetIdx() not in interacting}
    shown = [i for i in range(mol.GetNumAtoms()) if i not in hidden]
    centre = xy[shown].mean(axis=0)
    radius = float(np.max(np.linalg.norm(xy[shown] - centre, axis=1))) if shown else scale

    # Where each interaction starts on the ligand: one atom, or a ring centre for π interactions.
    edges = []
    for (_lig, res, kind, atoms), row in df.iterrows():
        if not str(row["components"]).startswith("ligand"):
            continue  # water-bridged edges have no ligand atom to start from
        if kind in net._LIG_PI_INTERACTIONS:
            origin = xy[list(atoms)].mean(axis=0)
        else:
            origin = xy[atoms[net._DISPLAYED_ATOM.get(kind, 0)]]
        edges.append((str(res), kind, origin, float(row["weight"])))
    residues = sorted({e[0] for e in edges})

    # Residues sit on a ring around the ligand, each in the direction of the atoms it touches;
    # nudging neighbours apart keeps the boxes from overlapping.
    angle = {}
    for res in residues:
        d = np.mean([e[2] for e in edges if e[0] == res], axis=0) - centre
        angle[res] = float(np.arctan2(d[1], d[0])) if np.linalg.norm(d) > 1e-6 else 0.0
    order = sorted(residues, key=lambda r: angle[r] % (2 * np.pi))
    gap = min(2 * np.pi / max(1, len(order)), np.radians(30))
    theta = _spread_angles([angle[r] for r in order], gap)
    ring = radius + 2.6 * scale
    pos = {r: centre + ring * np.array([np.cos(t), np.sin(t)]) for r, t in zip(order, theta, strict=True)}

    # Draw back to front: interaction lines, ligand bonds, atom labels, percentages, residue boxes.
    fig, ax = plt.subplots(figsize=(8, 8), dpi=dpi)
    for e_res, kind, origin, w in edges:
        end = pos[e_res]
        col = colors["interactions"].get(kind, "#dbdbdb")
        ax.plot(*zip(origin, end, strict=True), ls=(0, (4, 3)), color=col, lw=0.8 + 4 * w, zorder=1)

    # Ligand bonds: double bonds as two lines, aromatic ones with a dashed partner.
    for b in mol.GetBonds():
        i, j = b.GetBeginAtomIdx(), b.GetEndAtomIdx()
        if i in hidden or j in hidden:
            continue
        p, q = xy[i], xy[j]
        order_ = b.GetBondTypeAsDouble()
        if order_ == 1:
            ax.plot(*zip(p, q, strict=True), color="black", lw=1.6, zorder=2)
            continue
        # The second line sits on the side facing the ring (or ligand) centre, a bit shorter.
        ring_ids = next((r for r in mol.GetRingInfo().AtomRings() if i in r and j in r), None)
        inner = xy[list(ring_ids)].mean(axis=0) if ring_ids else centre
        u = (q - p) / (np.linalg.norm(q - p) or 1)
        n = np.array([-u[1], u[0]])
        n = n if np.dot(inner - (p + q) / 2, n) >= 0 else -n
        off, trim = n * 0.16 * scale, u * 0.15 * np.linalg.norm(q - p)
        dashed = order_ not in (2, 3)
        ax.plot(*zip(p, q, strict=True), color="black", lw=1.6, zorder=2)
        ax.plot(
            *zip(p + off + trim, q + off - trim, strict=True),
            color="black",
            lw=1.6,
            ls=(0, (3, 2)) if dashed else "-",
            zorder=2,
        )

    # Carbons are dots; other atoms get a label with their hydrogens and charge, as in the HTML map.
    for i in shown:
        atom = mol.GetAtomWithIdx(i)
        sym = atom.GetSymbol()
        if sym == "C":
            ax.scatter(*xy[i], s=10, color="black", zorder=3)
            continue
        n_h = sum(1 for n in atom.GetNeighbors() if n.GetIdx() in hidden)
        charge = atom.GetFormalCharge()
        label = sym + ("H" if n_h == 1 else f"H{n_h}" if n_h else "")
        label += "" if not charge else ("+" if charge > 0 else "-") if abs(charge) == 1 else f"{charge:+d}"
        ax.text(
            *xy[i],
            label,
            ha="center",
            va="center",
            fontsize=10,
            zorder=4,
            color=colors["atoms"].get(sym, "grey"),
            bbox={"boxstyle": "round,pad=0.15", "fc": "white", "ec": "none"},
        )

    for e_res, _kind, origin, w in edges:
        mid = (origin + pos[e_res]) / 2
        ax.text(
            *mid,
            f"{w * 100:.0f}%",
            fontsize=7,
            ha="center",
            va="center",
            zorder=4,
            color="#333333",
            bbox={"boxstyle": "round,pad=0.1", "fc": "white", "ec": "none", "alpha": 0.8},
        )

    for res in residues:
        kind = net.RESIDUE_TYPES.get(res[:3])
        ax.text(
            *pos[res],
            res,
            ha="center",
            va="center",
            fontsize=9,
            zorder=5,
            color="white" if kind == "Water" else "black",
            bbox={"boxstyle": "round,pad=0.35", "fc": colors["residues"].get(kind, "#dbdbdb"), "ec": "none"},
        )

    kinds = sorted({e[1] for e in edges})
    if kinds:
        ax.legend(
            [Line2D([], [], color=colors["interactions"].get(k, "#dbdbdb"), lw=3, ls="--") for k in kinds],
            kinds,
            loc="upper left",
            bbox_to_anchor=(1.0, 1.0),
            fontsize=8,
            frameon=False,
            title="Interaction",
        )

    # Frame everything with some padding and keep x and y on the same scale.
    pad = 1.2 * scale
    allxy = np.vstack([xy[shown], *pos.values()]) if pos else xy[shown]
    ax.set_xlim(allxy[:, 0].min() - pad, allxy[:, 0].max() + pad)
    ax.set_ylim(allxy[:, 1].min() - pad, allxy[:, 1].max() + pad)
    ax.set_aspect("equal")
    ax.axis("off")
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return buf.getvalue()


def _spread_angles(angles: list[float], gap: float):
    """Move sorted angles (radians) as little as possible so neighbours are at least
    ``gap`` apart around the circle (least-squares, solved block by block)."""
    # Pool-adjacent-violators: merge neighbouring blocks until every block's best start keeps the
    # gap to the next.
    a = np.sort(np.asarray(angles, dtype=float) % (2 * np.pi))
    n = len(a)
    if n < 2:
        return a
    # Cut the circle at its widest empty gap, so the angles become a line.
    gaps = np.diff(np.append(a, a[0] + 2 * np.pi))
    start = (int(np.argmax(gaps)) + 1) % n
    x = np.roll(a, -start)
    x[x < x[0]] += 2 * np.pi
    blocks: list[list[int]] = []  # each block: indices kept exactly `gap` apart
    pos = np.empty(n)
    for i in range(n):
        blocks.append([i])
        while len(blocks) > 1:
            prev, cur = blocks[-2], blocks[-1]
            s_prev = np.mean([x[k] - (k - prev[0]) * gap for k in prev])
            s_cur = np.mean([x[k] - (k - cur[0]) * gap for k in cur])
            if s_prev + len(prev) * gap <= s_cur + 1e-9:
                break
            blocks[-2:] = [prev + cur]

    for blk in blocks:
        s0 = np.mean([x[k] - (k - blk[0]) * gap for k in blk])
        for k in blk:
            pos[k] = s0 + (k - blk[0]) * gap
    return np.roll(pos, start)
