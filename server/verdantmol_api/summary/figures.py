"""Charts and tables for the master summary, drawn with Matplotlib.

Each `render_<tool>(result, body)` turns the tool's result (the same dict
its page receives) into an Output: PNG charts, CSV tables and short notes.
The charts mirror what the tool's page shows, on a white background so
the PDF prints well.
"""

import base64
import io
from dataclasses import dataclass, field

import numpy as np
from matplotlib.colors import ListedColormap
from matplotlib.figure import Figure

from verdantmol_api.science.interactions import PROLIF_DOCS_PAGE

# VerdantMol colours, darkened where needed to read on white.
GREEN = "#228B22"
CYAN = "#0193A6"
VIOLET = "#6236F1"
AMBER = "#C98A2B"
PALETTE = [GREEN, CYAN, VIOLET, AMBER, "#D9534F", "#3B7DD8", "#B05CC0", "#7FA637"]
INK = "#191A1E"
GRID = "#E3E4E8"
DPI = 200

Cell = str | int | float | None


@dataclass
class Chart:
    """A rendered PNG chart, with the file stem and title used in the PDF."""

    name: str  # file stem, e.g. "rmsd"
    title: str
    png: bytes
    width_px: int
    height_px: int


@dataclass
class Table:
    """Rows of a CSV file; the first row is the header."""

    name: str  # file stem, e.g. "rmsd"
    rows: list[list[Cell]]  # first row = header


@dataclass
class Output:
    """Everything one analysis adds to the summary: charts, tables and notes."""

    charts: list[Chart] = field(default_factory=list)
    tables: list[Table] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


# ── drawing helpers ────────────────────────────────────────────────────


def _style(ax, title: str, xlabel: str, ylabel: str) -> None:
    """Apply the summary's look: left-aligned title, small labels, light grid, open frame."""
    ax.set_title(title, loc="left", fontsize=11, fontweight="bold", color=INK)
    ax.set_xlabel(xlabel, fontsize=9, color=INK)
    ax.set_ylabel(ylabel, fontsize=9, color=INK)
    ax.tick_params(labelsize=8, colors="#4A4C55")
    ax.grid(True, color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)


def _png(fig: Figure, name: str, title: str) -> Chart:
    """Save a figure as a PNG Chart at the summary's resolution."""
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=DPI, facecolor="white")
    w, h = fig.get_size_inches()
    return Chart(name, title, buf.getvalue(), int(w * DPI), int(h * DPI))


def _new(w: float = 8.0, h: float = 3.4) -> tuple[Figure, object]:
    """A figure of the given size in inches with one set of axes."""
    fig = Figure(figsize=(w, h), layout="constrained")
    return fig, fig.add_subplot()


def series_chart(name, title, x, series, xlabel, ylabel, *, height=3.4, bars=False, categories=None) -> Chart:
    """series: list of (label, values, colour)."""
    fig, ax = _new(h=height)
    if bars:
        n = len(series)
        width = 0.8 / n
        pos = np.arange(len(x))
        for k, (label, values, colour) in enumerate(series):
            ax.bar(pos + (k - (n - 1) / 2) * width, values, width, label=label, color=colour)
        ax.set_xticks(pos, categories if categories is not None else [str(v) for v in x])
        if len(pos) > 12:
            ax.tick_params(axis="x", labelrotation=90, labelsize=6)
    else:
        for label, values, colour in series:
            ax.plot(x, values, label=label, color=colour, linewidth=1.1)
    _style(ax, title, xlabel, ylabel)
    if len(series) > 1:
        ax.legend(fontsize=8, frameon=False)
    return _png(fig, name, title)


def scatter_chart(name, title, sets, xlabel, ylabel, *, xlim=None, ylim=None, size=4.6) -> Chart:
    """sets: list of (label, xs, ys, colour)."""
    fig, ax = _new(w=size + 1.6, h=size)
    for label, xs, ys, colour in sets:
        ax.scatter(xs, ys, s=5, alpha=0.6, color=colour, label=label, linewidths=0)
    if xlim:
        ax.set_xlim(*xlim)
    if ylim:
        ax.set_ylim(*ylim)
    _style(ax, title, xlabel, ylabel)
    if len(sets) > 1:
        ax.legend(fontsize=7, frameon=False, markerscale=3, loc="center left", bbox_to_anchor=(1, 0.5))
    return _png(fig, name, title)


def _stats(values) -> str:
    """'mean · min · max' text for a series, ignoring missing values."""
    v = np.asarray([x for x in values if x is not None], dtype=float)
    return f"mean {v.mean():.3f} · min {v.min():.3f} · max {v.max():.3f}" if v.size else "no values"


def _columns(header: list[str], cols: list[list]) -> list[list[Cell]]:
    """Header plus rows built from equal-length columns."""
    return [header, *[list(row) for row in zip(*cols, strict=True)]]


# ── stability ──────────────────────────────────────────────────────────


def render_rmsd(r: dict, _b) -> Output:
    """RMSD chart and CSV, plus the ligand RMSD when it was computed."""
    out = Output()
    x = r["frames"]
    title = "Backbone RMSD" if r["fit_label"] == "backbone" else f"RMSD ({r['fit_label']})"
    out.charts.append(series_chart("rmsd", title, x, [("RMSD", r["rmsd"], GREEN)], "Frame", "RMSD (Å)"))
    out.notes.append(f"RMSD (Å): {_stats(r['rmsd'])}")
    header, cols = ["frame", "rmsd_A"], [x, r["rmsd"]]
    lig = r.get("ligand")
    if lig:
        out.notes.append(f"Ligand {lig['resname']} RMSD (Å): {_stats(lig['rmsd'])}")
        header.append("ligand_rmsd_A")
        cols.append(lig["rmsd"])
        sym = lig.get("symmetry")
        if not sym:
            out.charts.append(
                series_chart(
                    "ligand_rmsd",
                    f"Ligand RMSD ({lig['resname']})",
                    x,
                    [("Ligand RMSD", lig["rmsd"], VIOLET)],
                    "Frame",
                    "RMSD (Å)",
                )
            )
        else:
            out.notes.append(f"{sym['n_permutations']} symmetry permutations found")
            out.charts += [
                series_chart(
                    "ligand_rmsd_overlay",
                    "Ligand RMSD: both curves",
                    x,
                    [("Corrected", sym["rmsd_corrected"], GREEN), ("Uncorrected", lig["rmsd"], AMBER)],
                    "Frame",
                    "RMSD (Å)",
                ),
                series_chart(
                    "ligand_symmetry_mapping",
                    "Symmetry mapping chosen per frame (0 = identity)",
                    x,
                    [("Mapping", sym["chosen_mapping"], VIOLET)],
                    "Frame",
                    "Mapping",
                    height=2.4,
                ),
                series_chart(
                    "ligand_rmsd_corrected",
                    "Ligand RMSD with symmetry correction",
                    x,
                    [("Corrected", sym["rmsd_corrected"], GREEN)],
                    "Frame",
                    "RMSD (Å)",
                ),
                series_chart(
                    "ligand_rmsd_uncorrected",
                    "Ligand RMSD without symmetry correction",
                    x,
                    [("Uncorrected", lig["rmsd"], AMBER)],
                    "Frame",
                    "RMSD (Å)",
                ),
            ]
            header += ["ligand_rmsd_corrected_A", "mapping"]
            cols += [sym["rmsd_corrected"], sym["chosen_mapping"]]
    out.tables.append(Table("rmsd", _columns(header, cols)))
    return out


def render_rmsf(r: dict, _b) -> Output:
    """RMSF charts (top 30 residues and all residues) and CSV."""
    out = Output()
    res = r["residues"]
    ranked = sorted(res, key=lambda d: -d["rmsf"])
    top = ranked[:30]
    out.charts.append(
        series_chart(
            "rmsf_top30",
            "Top 30 by RMSF",
            list(range(len(top))),
            [("RMSF", [d["rmsf"] for d in top], GREEN)],
            "Residue",
            "RMSF (Å)",
            bars=True,
            categories=[d["residue"] for d in top],
        )
    )
    kind = "Cα" if r["atom_kind"] == "CA" else "P"
    out.charts.append(
        series_chart(
            "rmsf_per_residue",
            f"RMSF per residue ({kind})",
            [d["resid"] for d in res],
            [("RMSF", [d["rmsf"] for d in res], CYAN)],
            "Residue number",
            "RMSF (Å)",
        )
    )
    out.notes.append(f"RMSF (Å): {_stats([d['rmsf'] for d in res])}")
    out.tables.append(
        Table(
            "rmsf", [["residue", "resid", "rmsf_A"], *[[d["residue"], d["resid"], d["rmsf"]] for d in ranked]]
        )
    )
    return out


def render_rg(r: dict, _b) -> Output:
    """Radius of gyration charts and CSV for the macromolecule and the ligand."""
    out = Output()
    x = r["frames"]
    header, cols = ["frame"], [x]
    for key, name, file in (("macro", "Macromolecule", "macro"), ("ligand", "Ligand", "ligand")):
        part = r.get(key)
        if not part:
            continue
        if key == "ligand":
            name = f"Ligand ({part['resname']})"
        w, u = part["weighted"], part["unweighted"]
        out.charts += [
            series_chart(
                f"{file}_rg",
                f"{name} Rg — weighted vs unweighted",
                x,
                [("Mass-weighted", w, GREEN), ("Unweighted", u, CYAN)],
                "Frame",
                "Rg (Å)",
            ),
            series_chart(
                f"{file}_rg_weighted",
                f"{name} Rg — mass-weighted",
                x,
                [("Mass-weighted", w, GREEN)],
                "Frame",
                "Rg (Å)",
            ),
            series_chart(
                f"{file}_rg_unweighted",
                f"{name} Rg — unweighted",
                x,
                [("Unweighted", u, CYAN)],
                "Frame",
                "Rg (Å)",
            ),
        ]
        out.notes.append(f"{name} mass-weighted Rg (Å): {_stats(w)}")
        header += [f"{file}_rg_weighted_A", f"{file}_rg_unweighted_A"]
        cols += [w, u]
    out.tables.append(Table("rg", _columns(header, cols)))
    return out


def render_sasa(r: dict, _b) -> Output:
    """One SASA chart per residue or group, and a CSV with every series."""
    out = Output()
    x = r["frames"]
    header, cols = ["frame"], [x]

    def add(name: str, title: str, values: list, column: str) -> None:
        """Add one SASA series as a chart, a note and a CSV column."""
        out.charts.append(series_chart(name, title, x, [("SASA", values, GREEN)], "Frame", "Area (Å²)"))
        out.notes.append(f"{title} (Å²): {_stats(values)}")
        header.append(column)
        cols.append(values)

    for res in r["residues"]:
        if res.get("missing") or not res.get("values"):
            out.notes.append(f"No residue {res['resid']} in this macromolecule.")
            continue
        add(f"sasa_{res['label']}", f"SASA — {res['label']}", res["values"], f"{res['label']}_A2")
    if r.get("ligand"):
        add("sasa_ligand", f"SASA — ligand {r['ligand']['resname']}", r["ligand"]["values"], "ligand_A2")
    if r.get("bsa"):
        add("bsa", "Buried surface area (macro–ligand)", r["bsa"]["values"], "bsa_A2")
    out.tables.append(Table("sasa", _columns(header, cols)))
    return out


def render_com(r: dict, _b) -> Output:
    """COM distance chart and CSV, with notes describing both groups."""
    out = Output()
    out.charts.append(
        series_chart(
            "com_distance",
            "COM distance",
            r["frames"],
            [("Distance", r["distance"], GREEN)],
            "Frame",
            "Distance (Å)",
        )
    )
    for key in ("a", "b"):
        g = r[key]
        more = f" +{g['more']} more" if g["more"] else ""
        out.notes.append(f"{key.upper()}: {g['n_atoms']} atoms · {' '.join(g['first'])}{more}")
    out.notes.append(f"Distance (Å): {_stats(r['distance'])}")
    out.tables.append(Table("com_distance", _columns(["frame", "distance_A"], [r["frames"], r["distance"]])))
    return out


def render_cluster(r: dict, _b) -> Output:
    """PCA scatter coloured by cluster, a population chart, variance notes and CSV."""
    out = Output()
    labels = np.asarray(r["labels"])
    pc1, pc2 = np.asarray(r["pc1"]), np.asarray(r["pc2"])
    sets = [
        (
            f"Cluster {c['cluster']}",
            pc1[labels == c["cluster"]],
            pc2[labels == c["cluster"]],
            PALETTE[i % len(PALETTE)],
        )
        for i, c in enumerate(r["clusters"])
    ]
    out.charts.append(scatter_chart("cluster_pca", "PCA (coloured by cluster)", sets, "PC1 (Å)", "PC2 (Å)"))
    fig, ax = _new(h=2.8)
    ids = [c["cluster"] for c in r["clusters"]]
    ax.bar(
        [str(i) for i in ids],
        [c["population"] for c in r["clusters"]],
        color=[PALETTE[i % len(PALETTE)] for i in range(len(ids))],
    )
    _style(ax, "Cluster population", "Cluster", "Frames")
    out.charts.append(_png(fig, "cluster_population", "Cluster population"))
    out.notes.append(f"PC1 {r['pc_variance'][0]}% · PC2 {r['pc_variance'][1]}% of the variance")
    out.notes += [
        f"Cluster {c['cluster']}: {c['population']} frames, representative frame {c['representative']}"
        for c in r["clusters"]
    ]
    out.tables.append(
        Table(
            "clusters",
            _columns(["frame", "cluster", "pc1_A", "pc2_A"], [r["frames"], r["labels"], r["pc1"], r["pc2"]]),
        )
    )
    return out


DSSP_CODES = {"H": 0, "E": 1, "C": 2}


def render_dssp(r: dict, _b) -> Output:
    """Secondary structure map (residues by frames) and CSV."""
    out = Output()
    grid = np.array([[DSSP_CODES.get(ch, 2) for ch in row] for row in r["codes"]])
    fig, ax = _new(h=min(9.0, 1.6 + 0.02 * len(r["residues"])))
    ax.imshow(
        grid,
        aspect="auto",
        interpolation="nearest",
        cmap=ListedColormap([GREEN, VIOLET, "#D5D6DB"]),
        vmin=0,
        vmax=2,
    )
    f = r["fractions"]
    title = f"DSSP · Helix {100 * f['H']:.1f}% · Sheet {100 * f['E']:.1f}% · Coil {100 * f['C']:.1f}%"
    _style(ax, title, "Frame (column)", "Residue (row)")
    ax.grid(False)
    step = max(1, len(r["residues"]) // 20)
    ax.set_yticks(range(0, len(r["residues"]), step), r["residues"][::step], fontsize=6)
    fstep = max(1, len(r["frames"]) // 10)
    ax.set_xticks(range(0, len(r["frames"]), fstep), r["frames"][::fstep])
    out.charts.append(_png(fig, "dssp", title))
    out.notes.append("Green = helix (H), violet = sheet (E), grey = coil (C)")
    out.tables.append(
        Table(
            "dssp",
            [
                ["residue", *r["frames"]],
                *[[res, *codes] for res, codes in zip(r["residues"], r["codes"], strict=True)],
            ],
        )
    )
    return out


def _density(name: str, title: str, d: dict, colour: str) -> Chart:
    """Histogram with its KDE curve for one angle, from -180 to 180 degrees."""
    fig, ax = _new(h=2.6)
    centres = d["bin_centres"]
    width = centres[1] - centres[0] if len(centres) > 1 else 10
    ax.bar(centres, d["hist"], width=width, color="#C9CBD2", label="Histogram")
    ax.plot(np.linspace(-180, 180, len(d["kde"])), d["kde"], color=colour, label="KDE")
    ax.set_xlim(-180, 180)
    _style(ax, title, "Angle (°)", "Density (1/°)")
    ax.legend(fontsize=8, frameon=False)
    return _png(fig, name, title)


def render_phipsi(r: dict, _b) -> Output:
    """Phi/psi scatter of the chosen residues, angle densities and CSV."""
    out = Output()
    x = r["frames"]
    res = r["residues"]
    if r["missing"]:
        out.notes.append(f"Skipped (no φ and ψ): {', '.join(map(str, r['missing']))}")
    out.charts.append(
        scatter_chart(
            "ramachandran_overview",
            "Ramachandran Overview",
            [(d["label"], d["phi"], d["psi"], PALETTE[i % len(PALETTE)]) for i, d in enumerate(res)],
            "φ (°)",
            "ψ (°)",
            xlim=(-180, 180),
            ylim=(-180, 180),
        )
    )
    header, cols = ["frame"], [x]
    for i, d in enumerate(res):
        c, lab = PALETTE[i % len(PALETTE)], d["label"]
        out.charts += [
            _density(f"{lab}_phi_density", f"{lab} — φ density", d["phi_density"], c),
            _density(f"{lab}_psi_density", f"{lab} — ψ density", d["psi_density"], c),
            series_chart(
                f"{lab}_phi", f"{lab} — φ timeline", x, [("φ", d["phi"], c)], "Frame", "φ (°)", height=2.6
            ),
            series_chart(
                f"{lab}_psi", f"{lab} — ψ timeline", x, [("ψ", d["psi"], c)], "Frame", "ψ (°)", height=2.6
            ),
            scatter_chart(
                f"{lab}_ramachandran",
                f"{lab} — Ramachandran",
                [(lab, d["phi"], d["psi"], c)],
                "φ (°)",
                "ψ (°)",
                xlim=(-180, 180),
                ylim=(-180, 180),
                size=3.6,
            ),
        ]
        header += [f"{lab}_phi_deg", f"{lab}_psi_deg"]
        cols += [d["phi"], d["psi"]]
    out.tables.append(Table("phi_psi", _columns(header, cols)))
    return out


def render_chi(r: dict, _b) -> Output:
    """Density chart per residue and chi angle, and a CSV of the values."""
    out = Output()
    header, cols = [], []
    for i, d in enumerate(r["residues"]):
        out.notes += [f"{d['label']}: {n}" for n in d["notes"]]
        for c in d["chis"]:
            out.charts.append(
                _density(
                    f"{d['label']}_chi{c['chi']}", f"{d['label']} — χ{c['chi']}", c, PALETTE[i % len(PALETTE)]
                )
            )
            header.append(f"{d['label']}_chi{c['chi']}_deg")
            cols.append(c["values"])
    if cols:
        n = max(len(c) for c in cols)
        cols = [list(c) + [None] * (n - len(c)) for c in cols]
        out.tables.append(Table("chi", _columns(["frame_index", *header], [list(range(n)), *cols])))
    return out


def render_contacts(r: dict, _b) -> Output:
    """Contact map heatmap, top-contact notes and the matrix as CSV."""
    out = Output()
    m = np.asarray(r["matrix"], dtype=float)
    rows, cols_ = r["row_labels"], r["col_labels"]
    square = r["mode"] == "macro_macro"
    fig, ax = _new(w=7.2 if square else 8.0, h=6.4 if square else min(8.0, 1.8 + 0.12 * len(rows)))
    im = ax.imshow(m, aspect="auto", interpolation="nearest", cmap="Greens", vmin=0, vmax=1)
    fig.colorbar(im, ax=ax, label="Fraction of frames", shrink=0.8)
    kind = "Residue × residue" if square else "Ligand atom × residue"
    title = f"Contact map · {kind} · cutoff {r['cutoff_ang']} Å · {r['n_frames']} frames"
    _style(ax, title, "", "")
    ax.grid(False)
    for setter, labels in ((ax.set_yticks, rows), (ax.set_xticks, cols_)):
        step = max(1, len(labels) // 25)
        setter(range(0, len(labels), step), labels[::step], fontsize=5)
    ax.tick_params(axis="x", labelrotation=90)
    out.charts.append(_png(fig, f"contactmap_{r['mode']}", title))
    for t in r["top_contacts"][:10]:
        out.notes.append(f"{t['a']} – {t['b']}: {t['frequency']:.2f}")
    out.tables.append(
        Table(
            f"contactmap_{r['mode']}",
            [["", *cols_], *[[lab, *row] for lab, row in zip(rows, r["matrix"], strict=True)]],
        )
    )
    out.tables.append(
        Table(
            "top_contacts",
            [["a", "b", "frequency"], *[[t["a"], t["b"], t["frequency"]] for t in r["top_contacts"]]],
        )
    )
    return out


def render_native(r: dict, _b) -> Output:
    """Fraction of native contacts Q over the frames, and CSV."""
    out = Output()
    out.charts.append(
        series_chart(
            "native_contacts",
            "Fraction of native contacts Q(t)",
            r["frames"],
            [("Q", r["q"], GREEN)],
            "Frame",
            "Q",
        )
    )
    s = r["stats"]
    out.notes.append(
        f"Q: mean {s['mean']:.3f} · min {s['min']:.3f} · max {s['max']:.3f} · "
        f"{r['n_contacts']} reference contacts ({r['atom_kind']})"
    )
    out.tables.append(Table("native_contacts", _columns(["frame", "q"], [r["frames"], r["q"]])))
    return out


def render_prolif(r: dict, b) -> Output:
    """Interaction Map: the map, the plots or both, as the form's ``job`` asks."""
    out = Output()
    job = getattr(b, "job", "both")
    out.notes.append(f"{r['n_frames']} frames · {len(r['rows'])} interactions ≥ {r['threshold']}")
    out.notes.append(f"ProLIF {r.get('prolif_version') or '?'}; interaction definitions: {PROLIF_DOCS_PAGE}")
    if job in ("map", "both") and r.get("map_png"):
        out.charts.append(
            _raw_chart(r["map_png"], f"{b.ligand}_interaction_map", "Interaction map (ProLIF network)")
        )
        out.tables.append(
            Table(
                f"{b.ligand}_interaction_map",
                [
                    ["residue", "interaction", "ligand_atoms", "frequency", "distance_ang"],
                    *[
                        [e["residue"], e["interaction"], e["ligand_atoms"], e["frequency"], e["distance_ang"]]
                        for e in r.get("map_edges", [])
                    ],
                ],
            )
        )
    if job in ("plot", "both"):
        top = r["rows"][:30]
        if top:
            names = [f"{x['residue']} {x['interaction']}" for x in top]
            fig, ax = _new(h=max(2.4, 0.6 + 0.2 * len(top)))
            ax.barh(names[::-1], [x["frequency"] for x in top][::-1], color=GREEN)
            ax.set_xlim(0, 1)
            _style(ax, "Interaction frequency", "Fraction of frames", "")
            ax.tick_params(axis="y", labelsize=7)
            out.charts.append(_png(fig, f"{b.ligand}_interaction_frequency", "Interaction frequency"))
        if r.get("png"):
            out.charts.append(
                _raw_chart(r["png"], f"{b.ligand}_interaction_plot", "Interaction plot (ProLIF barcode)")
            )
        out.tables.append(
            Table(
                f"{b.ligand}_interactions",
                [
                    ["residue", "interaction", "frequency"],
                    *[[x["residue"], x["interaction"], x["frequency"]] for x in r["rows"]],
                ],
            )
        )
    return out


def _raw_chart(b64: str, name: str, title: str) -> Chart:
    """A PNG drawn elsewhere (by ProLIF or the map drawer), kept at its own size."""
    from PIL import Image

    raw = base64.b64decode(b64)
    w, h = Image.open(io.BytesIO(raw)).size
    return Chart(name, title, raw, w, h)


def render_rdf(r: dict, _b) -> Output:
    """Ion-water g(r) and coordination number n(r) charts, with the peak notes and CSV."""
    out = Output()
    rr = np.asarray(r["r"])
    base = f"rdf_{r['ion_resname']}{'_' + r['ion_atom'] if r.get('ion_atom') else ''}_{r['water_atom']}"
    for key, std, name, title, ylabel, x in (
        ("g_mean", "g_std", "g", "Ion–water g(r)", "g(r)", rr),
        ("n_mean", "n_std", "n", "Running coordination number n(r)", "n(r)", np.asarray(r["r_edge"])),
    ):
        fig, ax = _new()
        mean, sd = np.asarray(r[key]), np.asarray(r[std])
        ax.fill_between(
            x, mean - sd, mean + sd, color=GREEN, alpha=0.2, linewidth=0, label="± std across ions"
        )
        ax.plot(x, mean, color=GREEN, linewidth=1.3, label="Mean")
        _style(ax, f"{title} · {r['ion_resname']} – {r['water_resname']} {r['water_atom']}", "r (Å)", ylabel)
        ax.legend(fontsize=8, frameon=False)
        out.charts.append(_png(fig, f"{base}_{name}", title))
    s = r["summary"]
    fmt = lambda v, d=2: "—" if v is None else f"{v:.{d}f}"  # noqa: E731
    out.notes.append(
        f"{r['n_ions']} ions · {r['n_frames']} frames · "
        f"first peak {fmt(s['first_peak_r'])} Å (g = {fmt(s['first_peak_g'])}) · "
        f"first minimum {fmt(s['first_min_r'])} Å · CN {fmt(s['cn_mean'])} ± {fmt(s['cn_std'])}"
    )
    out.notes += r.get("warnings", [])
    out.tables.append(
        Table(
            f"{base}_mean",
            _columns(
                ["r_A", "g_mean", "g_std", "r_edge_A", "n_mean", "n_std"],
                [r["r"], r["g_mean"], r["g_std"], r["r_edge"], r["n_mean"], r["n_std"]],
            ),
        )
    )
    return out


# ── other ──────────────────────────────────────────────────────────────


def render_rama(r: dict, _b) -> Output:
    """Ramachandran plot over the reference regions, favoured/allowed shares and CSV."""
    out = Output()
    phi, psi = np.asarray(r["phi"], dtype=float), np.asarray(r["psi"], dtype=float)
    n_res = phi.shape[1] if phi.ndim == 2 else 0
    fig, ax = _new(w=6.4, h=5.4)
    bg = np.array([[int(ch) for ch in row] for row in r["backgrounds"]["general"]])
    ax.imshow(
        bg,
        origin="lower",
        extent=(-180, 180, -180, 180),
        cmap=ListedColormap(["white", "#DCEFD8", "#A9D8A0"]),
        vmin=0,
        vmax=2,
        interpolation="nearest",
    )
    if n_res:
        colour = np.broadcast_to(np.linspace(0, 1, n_res), phi.shape)
        sc = ax.scatter(phi.ravel(), psi.ravel(), c=colour.ravel(), cmap="jet", s=3, alpha=0.6, linewidths=0)
        fig.colorbar(sc, ax=ax, label="Sequence position (N → C)", shrink=0.8, ticks=[])
    ax.set_xlim(-180, 180)
    ax.set_ylim(-180, 180)
    ax.set_xticks(range(-180, 181, 60))
    ax.set_yticks(range(-180, 181, 60))
    s = r["summary"].get("all") or next((v for v in r["summary"].values() if v), None)
    title = f"Ramachandran plot · {r['n_frames']} frames"
    _style(ax, title, "φ (°)", "ψ (°)")
    out.charts.append(_png(fig, "ramachandran", title))
    for cls, v in r["summary"].items():
        if v:
            out.notes.append(
                f"{cls}: {v['n_residues']} residues · "
                f"{v['pct_favoured']}% favoured · {v['pct_allowed']}% allowed"
            )
    if s is None:
        out.notes.append("No residues with both φ and ψ.")
    rows = [["frame", "residue", "phi_deg", "psi_deg"]]
    for f, frame in enumerate(r["frame_numbers"]):
        rows += [[frame, res["label"], phi[f, k], psi[f, k]] for k, res in enumerate(r["residues"])]
    out.tables.append(Table("ramachandran", rows))
    return out


def render_pkatraj(r: dict, _b) -> Output:
    """Heatmap of residue pKa over frames, centred on the chosen pH, and CSV."""
    out = Output()
    vals = np.array([[np.nan if v is None else v for v in row] for row in r["pka"]], dtype=float)
    ph = r["ph"]
    span = max(1.0, float(np.nanmax(np.abs(vals - ph)))) if np.isfinite(vals).any() else 1.0
    fig, ax = _new(h=min(9.0, 1.6 + 0.16 * len(r["residues"])))
    im = ax.imshow(vals, aspect="auto", interpolation="nearest", cmap="RdBu", vmin=ph - span, vmax=ph + span)
    fig.colorbar(im, ax=ax, label=f"pKa (centre = pH {ph})", shrink=0.8)
    title = f"pKa over the trajectory · {len(r['residues'])} titratable residues"
    _style(ax, title, "Frame", "")
    ax.grid(False)
    ax.set_yticks(range(len(r["residues"])), r["residues"], fontsize=6)
    fstep = max(1, len(r["frames"]) // 10)
    ax.set_xticks(range(0, len(r["frames"]), fstep), r["frames"][::fstep])
    out.charts.append(_png(fig, "pka_trajectory", title))
    out.notes.append("Red = pKa below the pH (acidic), blue = above (basic)")
    out.tables.append(
        Table(
            "pka_trajectory",
            [
                ["residue", *r["frames"]],
                *[[res, *row] for res, row in zip(r["residues"], r["pka"], strict=True)],
            ],
        )
    )
    return out


def render_valence(r: dict, _b) -> Output:
    """Table of atoms with too many bonds, drawn as an image, and CSV."""
    out = Output()
    problems = [p for key in ("ligand", "macro") if r.get(key) for p in r[key]["problems"]]
    for key, name in (("ligand", "Ligand"), ("macro", "Macromolecule")):
        if r.get(key):
            out.notes.append(
                f"{name} ({r[key]['selection']}): {r[key]['n_atoms']:,} atoms, "
                f"{len(r[key]['problems'])} problems"
            )
    header = ["Residue", "Atom", "Element", "Explicit valence", "Allowed"]
    body = [[p["residue"], p["atom"], p["element"], p["valence"], p["allowed"]] for p in problems]
    fig = Figure(figsize=(8, 0.9 + 0.25 * max(1, len(body))), layout="constrained")
    ax = fig.add_subplot()
    ax.axis("off")
    if body:
        tbl = ax.table(cellText=body, colLabels=header, loc="upper center", cellLoc="left")
        tbl.auto_set_font_size(False)
        tbl.set_fontsize(8)
        title = f"Valence problems ({len(body)})"
    else:
        ax.text(0.0, 0.5, "✓ All valences are valid", fontsize=12, color=GREEN, transform=ax.transAxes)
        title = "Valence check"
    ax.set_title(title, loc="left", fontsize=11, fontweight="bold", color=INK)
    out.charts.append(_png(fig, "valence", title))
    out.tables.append(Table("valence", [header, *body]))
    return out


def render_geometry(r: dict, b) -> Output:
    """Angle or dihedral chart over frames, with notes and CSV."""
    out = Output()
    word = "Angle" if b.kind == "angle" else "Dihedral"
    title = f"{word}: {' – '.join(r['atoms'])}"
    out.charts.append(
        series_chart(
            b.kind, title, r["frames"], [(b.kind, r["values"], GREEN)], "Frame", f"{word} ({r['unit']})"
        )
    )
    s = r["stats"]
    out.notes.append(f"{word} ({r['unit']}): mean {s['mean']:.2f} · min {s['min']:.2f} · max {s['max']:.2f}")
    out.tables.append(
        Table(
            b.kind,
            _columns(
                ["frame", f"{b.kind}_{'deg' if r['unit'] == '°' else r['unit']}"], [r["frames"], r["values"]]
            ),
        )
    )
    return out


RENDERERS = {
    "rmsd": render_rmsd,
    "rmsf": render_rmsf,
    "rg": render_rg,
    "sasa": render_sasa,
    "com": render_com,
    "cluster": render_cluster,
    "dssp": render_dssp,
    "phipsi": render_phipsi,
    "chi": render_chi,
    "contacts": render_contacts,
    "native": render_native,
    "prolif": render_prolif,
    "rdf": render_rdf,
    "rama": render_rama,
    "pkatraj": render_pkatraj,
    "valence": render_valence,
    "dihedral": render_geometry,
    "angle": render_geometry,
}
