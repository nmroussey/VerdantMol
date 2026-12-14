"""PDF summaries of the Macromolecule and Ligand pages.

Each page's PDF uses the master summary's layout (report.write_document):
a cover with the loaded files (names only), the date and the app version,
a contents list, then one section per block of the page, with its numbers
as notes and its tables and drawings as figures.

A block that fails on its own (PROPKA, pkasolver, the ligand RMSD) gets a
failed section, like a failed analysis in the master summary; the rest of
the PDF is still written.
"""

import io
import tomllib
from collections.abc import Callable
from datetime import datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Literal

from matplotlib.figure import Figure
from pydantic import BaseModel, Field

from verdantmol_api.summary.figures import GREEN, INK, Chart, Output, Table, _png, series_chart
from verdantmol_api.summary.report import _name_only, _scrub, write_document

ROWS_PER_FIGURE = 40


def app_version() -> str:
    """The version in server/pyproject.toml (also when the package is not installed)."""
    try:
        return version("verdantmol-api")
    except PackageNotFoundError:
        pyproject = Path(__file__).resolve().parents[2] / "pyproject.toml"
        try:
            return tomllib.loads(pyproject.read_text())["project"]["version"]
        except (OSError, KeyError, tomllib.TOMLDecodeError):
            return "unknown"


class PageSummaryRequest(BaseModel):
    """Request for a one-page PDF of the Macromolecule or Ligand page."""

    page: Literal["macro", "ligand"]
    pdb_path: str
    dcd_path: str | None = None
    ligand: str = ""
    # Ligand page: net charge override (None = found automatically) and
    # the stride of its RMSD chart. Macromolecule page: pH of the PROPKA table.
    charge: int | None = None
    stride: int = Field(1, ge=1)
    ph: float = Field(7.2, ge=0, le=14)


# ── figures ────────────────────────────────────────────────────────────


def table_charts(name: str, title: str, header: list[str], rows: list[list]) -> list[Chart]:
    """A table as one or more figures of at most ROWS_PER_FIGURE rows."""
    if not rows:
        return []
    charts = []
    parts = [rows[i : i + ROWS_PER_FIGURE] for i in range(0, len(rows), ROWS_PER_FIGURE)]
    for k, part in enumerate(parts, 1):
        label = title if len(parts) == 1 else f"{title} ({k} of {len(parts)})"
        fig = Figure(figsize=(8, 0.55 + 0.22 * (len(part) + 1)), layout="constrained")
        ax = fig.add_subplot()
        ax.axis("off")
        cells = [["" if c is None else str(c) for c in row] for row in part]
        # Columns as wide as their longest text, so nothing is cut off.
        longest = [max(len(str(x)) for x in col) + 2 for col in zip(header, *cells, strict=True)]
        widths = [n / sum(longest) for n in longest]
        tbl = ax.table(cellText=cells, colLabels=header, colWidths=widths, loc="upper center", cellLoc="left")
        tbl.auto_set_font_size(False)
        tbl.set_fontsize(7.5)
        for (r, _c), cell in tbl.get_celld().items():
            cell.set_edgecolor("#D5D6DB")
            if r == 0:
                cell.set_facecolor("#EEF6EE")
                cell.set_text_props(fontweight="bold", color=INK)
        ax.set_title(label, loc="left", fontsize=11, fontweight="bold", color=INK)
        charts.append(_png(fig, name if len(parts) == 1 else f"{name}_{k}", label))
    return charts


def sequence_chart(sequence: str, dssp: str) -> Chart:
    """Sequence with its DSSP letters underneath, 60 residues a line."""
    width = 60
    lines = []
    for i in range(0, len(sequence), width):
        lines += [f"{i + 1:>5}  {sequence[i : i + width]}", f"{'':>5}  {dssp[i : i + width]}", ""]
    fig = Figure(figsize=(8, 0.6 + 0.19 * len(lines)), layout="constrained")
    ax = fig.add_subplot()
    ax.axis("off")
    ax.text(0, 1, "\n".join(lines), family="monospace", fontsize=9.5, va="top", color=INK)
    title = "Sequence and secondary structure (H helix · E strand · C coil)"
    ax.set_title(title, loc="left", fontsize=11, fontweight="bold", color=INK)
    return _png(fig, "secondary_structure", title)


def molecule_chart(mol, name: str, title: str, atoms: list[int] | None = None) -> Chart | None:
    """A 2D drawing on white, with optional highlighted atoms."""
    from rdkit import Chem
    from rdkit.Chem.Draw import rdMolDraw2D

    if mol is None or mol.GetNumAtoms() == 0:
        return None
    drawer = rdMolDraw2D.MolDraw2DCairo(640, 640)
    m = Chem.Mol(mol)
    atoms = atoms or []
    for k, i in enumerate(atoms, 1):
        m.GetAtomWithIdx(i).SetProp("atomNote", f"site {k}")
    rdMolDraw2D.PrepareAndDrawMolecule(
        drawer, m, highlightAtoms=atoms, highlightAtomColors={i: (0.75, 0.9, 0.75) for i in atoms}
    )
    drawer.FinishDrawing()
    return Chart(name, title, drawer.GetDrawingText(), 640, 640)


# ── sections ───────────────────────────────────────────────────────────

Section = tuple[str, str, Callable[[], Output]]  # label, settings text, builder


def _macro_sections(req: PageSummaryRequest) -> tuple[list[Section], dict]:
    """Sections of the Macromolecule page PDF, plus the report they are drawn from."""
    from verdantmol_api.science.macro_info import macro_report, protonation

    r = macro_report(req.pdb_path, req.dcd_path, req.ligand)
    s = r["summary"]

    def overview() -> Output:
        """Kind, chains, frames and the headline numbers (mass, pI, charge, GRAVY, Rg)."""
        out = Output()
        out.notes.append(
            f"{r['kind']} · {r['n_chains']} chain{'s' if r['n_chains'] != 1 else ''} · {r['n_frames']} frames"
        )
        if s:
            q = s["charge_7_4"]
            out.notes += [
                f"Total mass {s['mass_kda']} kDa · pI {s['pI']} · charge at pH 7.4 {q:+.2f}",
                f"GRAVY {s['gravy']} "
                + ("(water-loving, probably soluble)" if s["gravy"] < 0 else "(hydrophobic)"),
                f"Average Rg {s['rg_mean']} Å · Ramachandran outliers {s['rama_outliers_pct']}% "
                "(φ > 0°, non-terminal, frame 0)",
                f"pI and charge: Henderson–Hasselbalch with {s['pka_set']}.",
            ]
            rows = [
                ["Total mass", f"{s['mass_kda']} kDa"],
                ["pI", s["pI"]],
                ["Charge at pH 7.4", f"{q:+.2f}"],
                ["GRAVY", s["gravy"]],
                ["Average Rg", f"{s['rg_mean']} Å"],
                ["Ramachandran outliers", f"{s['rama_outliers_pct']}%"],
            ]
            out.charts += table_charts("global_summary", "Key numbers", ["Property", "Value"], rows)
            out.tables.append(Table("global_summary", [["property", "value"], *rows]))
        else:
            out.notes.append("No protein residues, so no mass, pI or charge.")
        return out

    def residues() -> Output:
        """Table of every non-solvent residue, with counts per type."""
        out = Output()
        header = ["Index", "Resid", "Residue", "Code", "Chain", "Type"]
        rows = [[x["index"], x["resid"], x["name"], x["code"], x["chain"], x["type"]] for x in r["residues"]]
        kinds: dict[str, int] = {}
        for x in r["residues"]:
            kinds[x["type"]] = kinds.get(x["type"], 0) + 1
        out.notes.append(", ".join(f"{n} {k}" for k, n in kinds.items()))
        out.charts += table_charts("residues", f"All non-solvent residues ({len(rows)})", header, rows)
        return out

    def secondary() -> Output:
        """Sequence coloured by secondary structure in frame 0."""
        out = Output()
        ss = r["secondary"]
        if not ss:
            out.notes.append("No protein, so no secondary structure.")
            return out
        c, n = ss["counts"], max(1, len(ss["dssp"]))
        out.notes.append(
            f"Helix {c['H']} ({100 * c['H'] / n:.0f}%) · strand {c['E']} ({100 * c['E'] / n:.0f}%) · "
            f"coil {c['C']} ({100 * c['C'] / n:.0f}%), frame 0"
        )
        out.charts.append(sequence_chart(ss["sequence"], ss["dssp"]))
        return out

    def bonds_and_site() -> Output:
        """Disulfide bonds, modified residues and the ligand's binding site."""
        out = Output()
        out.notes.append(f"{len(r['disulfides'])} disulfide bond{'s' if len(r['disulfides']) != 1 else ''}")
        out.charts += table_charts(
            "disulfides",
            "Disulfide bonds (CYX–CYX)",
            ["Cysteine A", "Cysteine B", "S–S distance (Å)"],
            [[d["a"], d["b"], d["distance"]] for d in r["disulfides"]],
        )
        if r["ptms"]:
            out.charts += table_charts(
                "ptms",
                "Post-translational modifications",
                ["Code", "Name", "Modification", "Count"],
                [[p["code"], p["name"], p["modification"], p["count"]] for p in r["ptms"]],
            )
        else:
            out.notes.append("No post-translational modifications found.")
        site = r["binding_site"]
        if site:
            out.notes.append(f"Ligand {req.ligand} binding site (within 4.5 Å, frame 0): {', '.join(site)}")
        elif req.ligand:
            out.notes.append(f"No residues within 4.5 Å of ligand {req.ligand}.")
        return out

    def pka() -> Output:
        """PROPKA table: pKa and charge state per residue, first frame against last."""
        p = protonation(req.pdb_path, req.dcd_path, req.ph)
        out = Output()
        changed = sum(x["changes"] for x in p["rows"])
        out.notes.append(
            f"Source: {p['source']} · {p['n_frames']} frames · frame 0 vs last frame · "
            f"{len(p['rows'])} titratable residues, {changed} change state at pH {p['ph']}"
        )
        header = [
            "No.",
            "Residue",
            "pKa, first frame",
            "pKa, last frame",
            "Protonation, first frame",
            "Protonation, last frame",
            "Change",
        ]
        rows = [
            [x["resid"], x["residue"], f"{x['pka_first']:.2f}", f"{x['pka_last']:.2f}",
             x["state_first"], x["state_last"], "Yes" if x["changes"] else "No"]
            for x in p["rows"]
        ]  # fmt: skip
        out.charts += table_charts("pka_protonation", "pKa & protonation state (PROPKA)", header, rows)
        return out

    sections: list[Section] = [
        ("Sequence and shape", "DSSP, frame 0", secondary),
        ("Key numbers", "frame 0 and the whole trajectory", overview),
        ("Links and ligand contacts", f"ligand = {req.ligand or 'none'}", bonds_and_site),
    ]
    if r["kind"] == "protein":
        sections.append(("Protonation", f"pH = {req.ph}", pka))
    sections.append(("Residue table", "solvent and ions left out", residues))
    return sections, r


def _ligand_sections(req: PageSummaryRequest) -> tuple[list[Section], dict]:
    """Sections of the Ligand page PDF, plus the report they are drawn from."""
    from rdkit import Chem
    from rdkit.Chem.Scaffolds import MurckoScaffold

    from verdantmol_api.science.ligand_info import (
        ligand_pka,
        ligand_report,
        ligand_rmsd_vs_structure,
        murcko_scaffold,
    )

    lig = req.ligand
    r = ligand_report(req.pdb_path, lig, req.charge)
    mol = Chem.MolFromSmiles(r["smiles"])

    def structure() -> Output:
        """SMILES, InChIKey, the charge used and a 2D drawing."""
        out = Output()
        out.notes += [
            f"SMILES: {r['smiles']}",
            f"InChIKey: {r['inchikey']}",
            f"Net charge used for bond orders: {r['charge_used']:+d}"
            + (" (set by hand)" if req.charge is not None else " (found automatically)"),
        ]
        chart = molecule_chart(mol, "structure", f"{lig} · 2D structure (frame 0)")
        out.charts += [chart] if chart else []
        return out

    def scaffold() -> Output:
        """Generic framework and Bemis-Murcko scaffold drawings (ring systems only)."""
        out = Output()
        sc = murcko_scaffold(mol)
        if not sc.GetNumAtoms():
            out.notes.append("No ring system, so no Bemis–Murcko scaffold.")
            return out
        for m, name, title in (
            (MurckoScaffold.MakeScaffoldGeneric(sc), "framework", "Molecular framework (generic)"),
            (sc, "scaffold", "Bemis–Murcko scaffold"),
        ):
            chart = molecule_chart(m, name, title)
            out.charts += [chart] if chart else []
        return out

    def properties() -> Output:
        """Physicochemical property table."""
        out = Output()
        rows = [[k, v] for k, v in r["properties"].items()]
        out.charts += table_charts("properties", "Physicochemical properties", ["Property", "Value"], rows)
        out.tables.append(Table("properties", [["property", "value"], *rows]))
        return out

    def druglike() -> Output:
        """Rule-of-five table and structural alert lists."""
        out = Output()
        out.notes.append(
            f"Lipinski Rule of 5: {r['ro5_violations']} violation{'s' if r['ro5_violations'] != 1 else ''}. "
            "Rules describe typical oral drugs; they do not make a molecule good or bad."
        )
        out.charts += table_charts(
            "rule_of_five",
            "Lipinski Rule of 5",
            ["Rule", "Value", "Pass"],
            [[x["rule"], x["value"], "✓" if x["pass"] else "✗"] for x in r["ro5"]],
        )
        out.charts += table_charts(
            "filters",
            "Filters and structural alerts",
            ["Filter", "Criteria", "Pass", "Hits"],
            [
                [f["name"], f["criteria"], "✓" if f["pass"] else "✗", ", ".join(f["hits"]) or "—"]
                for f in r["filters"]
            ],
        )
        return out

    def pka() -> Output:
        """Microstate pKa table from pkasolver, with the sites marked on a drawing."""
        p = ligand_pka(req.pdb_path, lig, req.charge)
        out = Output()
        if p["note"]:
            out.notes.append(p["note"])
        out.charts += table_charts(
            "ligand_pka",
            "Microstate pKa values (pkasolver)",
            ["Site", "Atom", "Element", "pKa"],
            [[k, s["atom_index"], s["element"], s["pka"]] for k, s in enumerate(p["sites"], 1)],
        )
        chart = molecule_chart(
            Chem.MolFromSmiles(p["smiles"]),
            "pka_sites",
            "Ionisable sites",
            [s["atom_index"] for s in p["sites"]],
        )
        if chart and p["sites"]:
            out.charts.append(chart)
        return out

    def rmsd() -> Output:
        """Ligand RMSD over frames against the loaded PDB."""
        res = ligand_rmsd_vs_structure(req.pdb_path, req.dcd_path or "", lig, req.stride)
        st = res["stats"]
        out = Output()
        out.notes.append(
            f"Heavy-atom RMSD to the loaded PDB after a backbone fit (no ligand refit, no symmetry "
            f"correction): mean {st['mean']:.2f} · min {st['min']:.2f} · max {st['max']:.2f} Å"
        )
        out.charts.append(
            series_chart(
                "ligand_rmsd", f"{lig} RMSD", res["frames"], [(lig, res["rmsd"], GREEN)], "Frame", "RMSD (Å)"
            )
        )
        out.tables.append(
            Table("ligand_rmsd", [["frame", "rmsd"], *zip(res["frames"], res["rmsd"], strict=True)])
        )
        return out

    q = "auto" if req.charge is None else f"{req.charge:+d}"
    sections: list[Section] = [
        ("Structure", f"ligand = {lig}, net charge = {q}", structure),
        ("Properties", "RDKit descriptors, ESOL, QED, SA score", properties),
        ("Rule checks", "Rule of 5, Veber, Ghose, PAINS, Brenk", druglike),
        ("Ring skeleton", "Bemis–Murcko", scaffold),
        ("Protonation (pKa)", f"net charge = {q}", pka),
    ]
    if req.dcd_path:
        sections.append(("Movement during the run", f"stride = {req.stride}", rmsd))
    return sections, r


def build_page_pdf(req: PageSummaryRequest, when: datetime | None = None) -> tuple[bytes, str]:
    """The page's PDF and a download file name. Raises ValueError when the
    page itself cannot be built (e.g. no such ligand)."""
    when = when or datetime.now()
    if req.page == "ligand" and not req.ligand.strip():
        raise ValueError("This system has no ligand, so there is no Ligand page summary.")
    macro = req.page == "macro"
    sections, _ = (_macro_sections if macro else _ligand_sections)(req)
    group = "Macromolecule" if macro else f"Ligand {req.ligand}"

    items, outputs, settings = [], [], []
    for label, setting, build in sections:
        item = {"label": label, "group": group, "state": "done", "error": None, "n_charts": 0}
        try:
            out = build()
            item["n_charts"] = len(out.charts)
            outputs.append(out)
        except Exception as exc:  # one block failing must not lose the rest
            item.update(state="failed", error=_scrub(str(exc)) or type(exc).__name__)
            outputs.append(None)
        items.append(item)
        settings.append(setting)

    fields = [
        ("Topology", _name_only(req.pdb_path) or ""),
        ("Trajectory", _name_only(req.dcd_path) or "none (topology frames only)"),
    ]
    fields += [("pH", str(req.ph))] if macro else [("Ligand", req.ligand)]
    fields += [("App version", f"VerdantMol {app_version()}")]
    title = "Macromolecule summary" if macro else "Ligand summary"
    stem = Path(req.pdb_path).stem
    name = (
        f"VerdantMol_{'macromolecule' if macro else 'ligand_' + req.ligand}_{stem}_{when:%Y-%m-%d_%H%M}.pdf"
    )
    buf = io.BytesIO()
    write_document(
        buf, title, fields, items, outputs, settings, when, f"VerdantMol {title.lower()} · {stem}", "sections"
    )
    return buf.getvalue(), name
