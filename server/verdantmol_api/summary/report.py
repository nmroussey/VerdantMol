"""Run the chosen analyses one after another and write the master summary.

Output, all inside <output_dir>/<folder_name>/:
    <folder_name>.pdf   every chart, one section per analysis (always)
    csv/NN_<tool>/      the tables behind the charts (optional)
    png/NN_<tool>/      each chart as its own PNG (optional)
    parameters.json     what was run, with which settings, and how it went

An analysis that fails is reported in its PDF section and in
parameters.json; the others carry on.
"""

import csv
import io
import json
import re
import textwrap
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import numpy as np
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure
from PIL import Image
from pydantic import BaseModel, Field, ValidationError

from verdantmol_api.summary.catalog import BY_ID
from verdantmol_api.summary.figures import GREEN, INK, RENDERERS, Chart, Output

# Files this process wrote, so only those can be downloaded or revealed.
WRITTEN: set[str] = set()


class SummaryItem(BaseModel):
    """One analysis to include: its tool id and the settings from its form."""

    tool: str
    params: dict = {}


class SummaryRequest(BaseModel):
    """Everything a summary run needs: the system, the analyses, where to write
    and whether to also save each table as CSV and each chart as PNG.
    """

    pdb_path: str
    dcd_path: str | None = None
    stride: int = Field(1, ge=1)
    ligand: str = ""
    analyses: list[SummaryItem]
    output_dir: str
    folder_name: str = ""
    save_csv: bool = False
    save_png: bool = False


def default_folder_name(now: datetime | None = None) -> str:
    """Output folder name stamped with the date and time."""
    return f"VerdantMol_summary_{(now or datetime.now()):%Y-%m-%d_%H%M%S}"


_SAFE_FOLDER = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _.\-]{0,120}")


def _name_only(path: str | None) -> str | None:
    """Just the file or folder name, so shared reports never show where
    files sit on this computer (user name, home folder)."""
    return Path(path).name if path else path


def _scrub(text: str) -> str:
    """Hide the home folder in free text such as error messages."""
    return text.replace(str(Path.home()), "~")


def _message(e: ValidationError) -> str:
    """A pydantic validation error as one readable line ('field: problem; ...')."""
    return "; ".join(f"{'.'.join(map(str, d['loc'])) or 'value'}: {d['msg']}" for d in e.errors())


def build_body(req: SummaryRequest, item: SummaryItem) -> BaseModel:
    """The tool's own request model, filled with the session's files, stride
    and ligand, then the settings chosen for this analysis."""
    analysis = BY_ID[item.tool]
    model = analysis.body
    common = {"pdb_path": req.pdb_path, "dcd_path": req.dcd_path, "stride": req.stride, "ligand": req.ligand}
    merged = (
        {k: v for k, v in common.items() if k in model.model_fields} | (analysis.defaults or {}) | item.params
    )
    return model(**merged)


def check(req: SummaryRequest) -> dict:
    """Everything that can be checked before running: the output folder and
    every analysis's parameters. Empty `problems` means ready to go."""
    problems: dict[str, str] = {}
    seen: set[str] = set()
    if not req.analyses:
        problems["_"] = "Tick at least one analysis."
    for item in req.analyses:
        analysis = BY_ID.get(item.tool)
        if analysis is None:
            problems[item.tool] = "Unknown analysis."
            continue
        if item.tool in seen:
            problems[item.tool] = "Listed twice."
            continue
        seen.add(item.tool)
        try:
            body = build_body(req, item)
        except ValidationError as e:
            problems[item.tool] = _message(e)
            continue
        if msg := analysis.precheck(body):
            problems[item.tool] = msg

    name = req.folder_name.strip() or default_folder_name()
    folder_problem = None
    parent = Path(req.output_dir).expanduser()
    if not _SAFE_FOLDER.fullmatch(name) or name in (".", ".."):
        folder_problem = "Folder name: use letters, numbers, spaces, _ - or . (no slashes)."
    elif not parent.is_dir():
        folder_problem = f"Output location not found: {parent}"
    elif (parent / name).exists() and any((parent / name).iterdir()):
        folder_problem = (
            f"A folder named '{name}' already exists there and is not empty. Choose another name."
        )
    return {"problems": problems, "folder_problem": folder_problem, "folder": str(parent.resolve() / name)}


def _stem(text: str) -> str:
    """File-name-safe version of a chart or table name."""
    return re.sub(r"[^A-Za-z0-9_.\-]+", "_", text).strip("_") or "chart"


def _write_files(out: Output, index: int, tool: str, folder: Path, save_csv: bool, save_png: bool) -> None:
    """Save one analysis's tables as CSV and charts as PNG, in a numbered sub-folder."""
    sub = f"{index:02d}_{tool}"
    if save_csv:
        d = folder / "csv" / sub
        d.mkdir(parents=True, exist_ok=True)
        for t in out.tables:
            with open(d / f"{_stem(t.name)}.csv", "w", newline="", encoding="utf-8") as fh:
                csv.writer(fh).writerows(["" if c is None else c for c in row] for row in t.rows)
    if save_png:
        d = folder / "png" / sub
        d.mkdir(parents=True, exist_ok=True)
        used: set[str] = set()
        for c in out.charts:
            stem, n = _stem(c.name), 2
            while stem in used:  # two charts with one name keep both files
                stem, n = f"{_stem(c.name)}_{n}", n + 1
            used.add(stem)
            (d / f"{stem}.png").write_bytes(c.png)


def _settings_text(body: BaseModel) -> str:
    """The settings an analysis ran with, as one line for its PDF section."""
    skip = {"pdb_path", "dcd_path"}
    parts = []
    for k, v in body.model_dump().items():
        if k in skip or v in ("", None, [], {}):
            continue
        # ProLIF's job: which outputs the summary got (map, plot or both).
        parts.append(f"output = {v}" if k == "job" else f"{k} = {v}")
    return ", ".join(parts) or "defaults"


# ── PDF layout ─────────────────────────────────────────────────────────

PAGE_W, PAGE_H = 8.27, 11.69  # A4, inches
MARGIN = 0.6
TOP = PAGE_H - 0.75
BOTTOM = 0.7
WIDTH = PAGE_W - 2 * MARGIN
LINE = 0.19


class _Page:
    """One PDF page being laid out from the top down: text lines and chart images."""

    def __init__(self) -> None:
        """Start an empty page with the cursor at the top margin."""
        self.ops: list[tuple] = []
        self.y = TOP  # next free height from the bottom, inches

    def text(
        self,
        s: str,
        size: float = 9,
        color: str = INK,
        weight: str = "normal",
        x: float = MARGIN,
        gap: float = LINE,
    ) -> None:
        """Add a line of text at the cursor and move down by `gap` inches."""
        self.ops.append(("text", x, self.y, s, size, color, weight))
        self.y -= gap

    def image(self, chart: Chart, w: float, h: float) -> None:
        """Add a chart centred at the cursor, w by h inches, and move below it."""
        self.ops.append(("image", MARGIN + (WIDTH - w) / 2, self.y - h, w, h, chart))
        self.y -= h + 0.22


def _wrap(s: str, width: int = 105) -> list[str]:
    """Wrap a long line for the PDF (an empty string gives one empty line)."""
    return textwrap.wrap(s, width) or [""]


def _section_pages(n: int, item: dict, out: Output | None, settings: str) -> list[_Page]:
    """Lay out one analysis: heading, settings, then its notes and charts.

    Starts a new page when the next block does not fit. A failed analysis
    shows its error instead of charts.
    """
    page = _Page()
    pages = [page]
    page.text(f"{n}. {item['label']}", size=16, weight="bold", gap=0.3)
    page.text(item["group"], size=9, color="#6B6E78", gap=0.26)
    for line in _wrap(f"Settings: {settings}"):
        page.text(line, size=8, color="#4A4C55", gap=0.16)
    page.y -= 0.08
    if item["state"] == "failed":
        page.text(
            "✗ This analysis failed, so it has no charts.", size=10, color="#B3261E", weight="bold", gap=0.24
        )
        for line in _wrap(item["error"] or "Unknown error", 95)[:20]:
            page.text(line, size=9, color="#B3261E", gap=0.17)
        return pages
    notes = out.notes if out else []
    for note in notes[:14]:
        for line in _wrap(f"• {note}", 110):
            page.text(line, size=8.5, gap=0.165)
    if len(notes) > 14:
        page.text(f"… {len(notes) - 14} more lines in the CSV files", size=8.5, color="#6B6E78", gap=0.165)
    page.y -= 0.1
    if out and not out.charts:
        page.text("No charts for this analysis.", size=9, color="#6B6E78")
    for chart in out.charts if out else []:
        w = min(WIDTH, chart.width_px / 200)
        h = w * chart.height_px / chart.width_px
        tallest = TOP - BOTTOM - 0.4
        if h > tallest:
            w, h = w * tallest / h, tallest
        if page.y - h < BOTTOM:
            page = _Page()
            pages.append(page)
            page.text(f"{n}. {item['label']} (continued)", size=10, color="#6B6E78", weight="bold", gap=0.3)
        page.image(chart, w, h)
    return pages


def _cover(
    title: str,
    fields: list[tuple[str, str]],
    items: list[dict],
    starts: list[int],
    when: datetime,
    unit: str = "analyses",
) -> _Page:
    """Cover page: title, date, the run's facts (label, value), then contents."""
    page = _Page()
    page.text("VerdantMol", size=11, color=GREEN, weight="bold", gap=0.3)
    page.text(title, size=24, weight="bold", gap=0.45)
    page.text(f"Created {when:%Y-%m-%d %H:%M}", size=9, color="#4A4C55", gap=0.3)
    for label, value in fields:
        lines = _wrap(value, 85)
        page.text(f"{label}:", size=9, weight="bold", gap=0)
        for line in lines:
            page.text(line, size=9, x=MARGIN + 1.25)
    page.y -= 0.2
    done = sum(i["state"] == "done" for i in items)
    page.text("Contents", size=13, weight="bold", gap=0.28)
    page.text(
        f"{done} of {len(items)} {unit} finished"
        + ("" if done == len(items) else f", {len(items) - done} failed"),
        size=9,
        color="#4A4C55",
        gap=0.26,
    )
    for n, (item, start) in enumerate(zip(items, starts, strict=True), 1):
        ok = item["state"] == "done"
        mark, colour = ("✓", GREEN) if ok else ("✗", "#B3261E")
        page.ops.append(("text", MARGIN, page.y, mark, 10, colour, "bold"))
        page.ops.append(("text", PAGE_W - MARGIN - 0.6, page.y, f"page {start}", 9, "#4A4C55", "normal"))
        n_charts = item["n_charts"]
        detail = (f"{n_charts} chart" + ("" if n_charts == 1 else "s")) if ok else "failed"
        page.text(f"{n}. {item['label']}  ·  {detail}", size=10, x=MARGIN + 0.25, gap=0.24)
    return page


def _draw(pdf: PdfPages, page: _Page, number: int, total: int, footer: str) -> None:
    """Render a laid-out page into the PDF, with the footer and page number."""
    fig = Figure(figsize=(PAGE_W, PAGE_H))
    for op in page.ops:
        if op[0] == "text":
            _, x, y, s, size, color, weight = op
            fig.text(x / PAGE_W, y / PAGE_H, s, fontsize=size, color=color, fontweight=weight, va="top")
        else:
            _, x, y, w, h, chart = op
            ax = fig.add_axes((x / PAGE_W, y / PAGE_H, w / PAGE_W, h / PAGE_H))
            ax.imshow(np.asarray(Image.open(io.BytesIO(chart.png)).convert("RGB")), interpolation="none")
            ax.set_axis_off()
    fig.text(
        0.5,
        0.35 / PAGE_H,
        f"{footer} · page {number} of {total}",
        ha="center",
        fontsize=7,
        color="#8A8D96",
    )
    pdf.savefig(fig)


def write_document(
    target: Path | io.BytesIO,
    title: str,
    fields: list[tuple[str, str]],
    items: list[dict],
    outputs: list[Output | None],
    settings: list[str],
    when: datetime,
    meta_title: str,
    unit: str = "analyses",
) -> int:
    """Lay out a cover page and one section per item, and write the PDF.

    Shared by the master summary and the Macromolecule / Ligand page
    summaries. Each item needs label, group, state, error and n_charts.
    Returns the number of pages.
    """
    sections = [
        _section_pages(n, it, out, s)
        for n, (it, out, s) in enumerate(zip(items, outputs, settings, strict=True), 1)
    ]
    starts, page_no = [], 2  # page 1 is the cover
    for sec in sections:
        starts.append(page_no)
        page_no += len(sec)
    pages = [_cover(title, fields, items, starts, when, unit), *[p for sec in sections for p in sec]]
    meta = {"Title": meta_title, "Creator": "VerdantMol"}
    with PdfPages(target, metadata=meta) as pdf:
        for k, page in enumerate(pages, 1):
            _draw(pdf, page, k, len(pages), f"VerdantMol {title.lower()}")
    return len(pages)


def write_pdf(
    path: Path,
    req: SummaryRequest,
    items: list[dict],
    outputs: list[Output | None],
    settings: list[str],
    when: datetime,
) -> int:
    """Write the whole summary PDF: a cover page, then one section per analysis.

    Returns the number of pages written.
    """
    fields = [
        ("Topology", _name_only(req.pdb_path)),
        ("Trajectory", _name_only(req.dcd_path) or "none (topology frames only)"),
        ("Stride", str(req.stride)),
        ("Ligand", req.ligand or "none"),
        ("Output folder", path.parent.name),
    ]
    return write_document(
        path,
        "Master summary",
        fields,
        items,
        outputs,
        settings,
        when,
        f"VerdantMol master summary · {path.stem}",
    )


# ── the background task ───────────────────────────────────────────────


def run_summary(params: dict, report: Callable[[dict], None] = lambda _p: None) -> dict:
    """Background task "master_summary": params = SummaryRequest fields."""
    req = SummaryRequest(**params)
    plan = check(req)
    if plan["problems"] or plan["folder_problem"]:
        first = plan["folder_problem"] or next(iter(plan["problems"].values()))
        raise ValueError(first)
    folder = Path(plan["folder"])
    folder.mkdir(parents=True, exist_ok=True)
    when = datetime.now()

    items = [
        {
            "tool": it.tool,
            "label": BY_ID[it.tool].label,
            "group": BY_ID[it.tool].group,
            "state": "queued",
            "error": None,
            "seconds": None,
            "n_charts": 0,
        }
        for it in req.analyses
    ]
    outputs: list[Output | None] = []
    settings: list[str] = []

    def tell(stage: str) -> None:
        """Send the current stage and per-analysis states to the browser."""
        report({"stage": stage, "folder": str(folder), "items": [dict(i) for i in items]})

    for k, (it, item) in enumerate(zip(req.analyses, items, strict=True), 1):
        item["state"] = "running"
        tell("analyses")
        start = time.perf_counter()
        body = build_body(req, it)
        settings.append(_settings_text(body))
        try:
            result = BY_ID[it.tool].compute(body)
            out = RENDERERS[it.tool](result, body)
            _write_files(out, k, it.tool, folder, req.save_csv, req.save_png)
            item.update(state="done", n_charts=len(out.charts))
            outputs.append(out)
        except Exception as exc:  # one failure must not lose the rest
            item.update(state="failed", error=_scrub(str(exc)) or type(exc).__name__)
            outputs.append(None)
        item["seconds"] = round(time.perf_counter() - start, 1)

    tell("pdf")
    pdf_path = folder / f"{folder.name}.pdf"
    n_pages = write_pdf(pdf_path, req, items, outputs, settings, when)
    record = {
        "created": when.isoformat(timespec="seconds"),
        "request": {
            **req.model_dump(exclude={"output_dir"}),
            "pdb_path": _name_only(req.pdb_path),
            "dcd_path": _name_only(req.dcd_path),
        },
        "pdf": pdf_path.name,
        "pages": n_pages,
        "analyses": [{**i, "settings": s} for i, s in zip(items, settings, strict=True)],
    }
    (folder / "parameters.json").write_text(
        json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    WRITTEN.update({str(pdf_path), str(folder)})
    tell("done")
    return {
        "folder": str(folder),
        "pdf": str(pdf_path),
        "pages": n_pages,
        "items": items,
        "n_failed": sum(i["state"] == "failed" for i in items),
        "csv": req.save_csv,
        "png": req.save_png,
    }
