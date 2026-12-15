<img src="../docs/images/logo-square-500.png" alt="VerdantMol logo" width="80">

# VerdantMol

**Molecules, made workable.** VerdantMol is a local workbench for molecular dynamics (MD). It lets you
set up OpenMM simulations, analyse trajectories and convert trajectory files, all on your own machine.
Nothing is uploaded anywhere.

It is built to be **useful** (real analyses you can export and build on) and **educational**. Every
analysis tool has a **?** box that downloads a short, commented Python script reproducing exactly how
its numbers were made, so you can read, run and change the method yourself.

---

![VerdantMol start page: the logo, the tagline "Molecules, made workable." and a green "Select a module" button on a dark background](../docs/images/landing.png)

## Contents

1. [Quick start](#1-quick-start)
2. [Installation in detail](#2-installation-in-detail)
3. [A first session: the trypsin example](#3-a-first-session-the-trypsin-example)
4. [The "?" scripts: learning from the code](#4-the--scripts-learning-from-the-code)
5. [Tool guide](#5-tool-guide)
6. [Outputs and files](#6-outputs-and-files)
7. [Troubleshooting](#7-troubleshooting)
8. [Known limitations](#8-known-limitations)
9. [For developers](#9-for-developers)
10. [Glossary](#10-glossary)
11. [Credits and licences](#11-credits-and-licences)

---

## 1. Quick start

You need macOS (tested) or Linux (see [linux/README.md](../linux/README.md) for the extra system packages) with [uv](https://docs.astral.sh/uv/), [Node.js](https://nodejs.org/) 22.12
or newer and, for MD Setup only, [conda](https://docs.conda.io/) (Miniforge works well).

```bash
git clone <this repository> verdant_mol
cd verdant_mol
./start.sh
```

Then open **http://localhost:5273**. Go to **Simulation Analysis**, press **Try the bundled trypsin example**,
open **Reading options** and set **Ligand residue name** to `BEN`, then press **Open →**.

Press **Ctrl-C** in the terminal to stop everything.

---

## 2. Installation in detail

### 2.1 What runs where

VerdantMol is three small local services that `start.sh` starts together:

| Part | Folder | Port (default) | What it does |
| --- | --- | --- | --- |
| Web app | `web/` | **5273** | The interface (React, Vite, Tailwind). |
| Analysis API | `server/` | **8100** | All analyses and file handling (FastAPI with MDTraj, RDKit, ProLIF, PROPKA, SciPy). |
| MD engine | `md-engine/` | **8193** | Builds, tests and runs OpenMM simulations for MD Setup. |

All three listen on `127.0.0.1` only, so nothing is reachable from other machines.

### 2.2 Requirements

| Tool | Why | Install (macOS) |
| --- | --- | --- |
| **uv** | Creates the API's Python 3.12 environment (downloads Python 3.12.7 if needed) and installs its packages | `brew install uv` |
| **Node.js + npm** | Runs the web app (Node 22.12 or newer; tested on 25.4) | `brew install node` |
| **conda** (optional) | Creates the MD engine's environment (OpenMM, AmberTools) | `brew install --cask miniforge` |

Without conda everything except MD Setup works; `start.sh` says so and carries on.

### 2.3 First run

```bash
./start.sh
```

On the first run it:

1. runs `uv sync --locked` in `server/`, installing the exact versions in `uv.lock` (mdtraj, numpy,
   scipy, rdkit, prolif 2.2.3, MDAnalysis, propka, fastapi and so on, plus open-source PyMOL as the
   `pymol` extra);
2. fetches **pkasolver** (ligand pKa; not on PyPI) into `server/.vendor/` at a pinned commit with
   `server/scripts/fetch_pkasolver.sh` (needs `git`), and installs it with PyTorch as the `pka` extra;
3. runs `npm ci` in `web/` (exact versions from `package-lock.json`);
4. creates the MD engine's conda environment in `md-engine/.conda-env` (several minutes, once): on
   Apple silicon from the exact lock `md-engine/conda-osx-arm64.lock`, elsewhere from the exact
   versions in `md-engine/environment.yml`.

Later runs start in a few seconds.

### 2.4 Options

| Variable | Default | Meaning |
| --- | --- | --- |
| `WEB_PORT` | 5273 | Port for the web app |
| `API_PORT` | 8100 | Port for the analysis API |
| `ENGINE_PORT` | 8193 | Port for the MD engine |
| `ENGINE_PYTHON` | `md-engine/.conda-env/bin/python` | Use the Python of an OpenMM environment you already have |
| `VERDANTMOL_OUTPUTS` | `~/VerdantMol_outputs` | Where converted files, cluster frames and MD runs are written |

Example: `WEB_PORT=5300 API_PORT=8200 ./start.sh`. Avoid port 6000: browsers refuse to open it.

### 2.5 Running the parts by hand

```bash
# API
cd server && uv run --locked --extra pka --extra pymol uvicorn verdantmol_api.main:app --host 127.0.0.1 --port 8100
# Web (another terminal)
cd web && VERDANTMOL_API=http://127.0.0.1:8100 npx vite --port 5273
# MD engine (optional)
cd md-engine && .conda-env/bin/python -m uvicorn server:app --host 127.0.0.1 --port 8193
```

### 2.6 Pinned versions

There is no Docker image, so every package is pinned to an exact version and installed from a lock
file: `server/uv.lock` (API, with hashes), `web/package-lock.json` (web app, with hashes) and
`md-engine/conda-osx-arm64.lock` (MD engine on Apple silicon: every package, build and md5).
`start.sh` installs only from these. The key packages:

<!-- pinned-versions -->
| Part | Package | Version | Locked in |
| --- | --- | --- | --- |
| API | `python` | 3.12.7 | `server/.python-version` |
| API | `mdtraj` | 1.11.2 | `server/uv.lock` |
| API | `mdanalysis` | 2.11.0 | `server/uv.lock` |
| API | `rdkit` | 2026.9.3 | `server/uv.lock` |
| API | `prolif` | 2.2.3 | `server/uv.lock` |
| API | `numpy` | 2.5.5 | `server/uv.lock` |
| API | `scipy` | 1.18.1 | `server/uv.lock` |
| API | `matplotlib` | 3.11.2 | `server/uv.lock` |
| API | `propka` | 3.5.1 | `server/uv.lock` |
| API | `pymol-open-source-whl` | 3.2.0.3 | `server/uv.lock` |
| API | `torch` | 2.15.0 | `server/uv.lock` |
| API | `torch-geometric` | 2.8.1 | `server/uv.lock` |
| API | `fastapi` | 0.166.0 | `server/uv.lock` |
| API | `llama-cpp-python` (optional assistant) | 0.3.38 | `server/uv.lock` |
| API | `pkasolver` (git commit) | 96db973 | `server/scripts/fetch_pkasolver.sh` |
| MD engine | `python` | 3.11.18 | `md-engine/conda-osx-arm64.lock` |
| MD engine | `openmm` | 8.6.1 | `md-engine/conda-osx-arm64.lock` |
| MD engine | `openmmforcefields` | 0.16.0 | `md-engine/conda-osx-arm64.lock` |
| MD engine | `openff-toolkit-base` | 0.18.0 | `md-engine/conda-osx-arm64.lock` |
| MD engine | `ambertools` | 26.0 | `md-engine/conda-osx-arm64.lock` |
| MD engine | `rdkit` | 2025.09.6 | `md-engine/conda-osx-arm64.lock` |
| MD engine | `numpy` | 1.26.4 | `md-engine/conda-osx-arm64.lock` |
| Web | `node` | 25.4.0 | `web/.nvmrc` |
| Web | `react` | 19.3.1 | `web/package-lock.json` |
| Web | `vite` | 8.4.2 | `web/package-lock.json` |
| Web | `typescript` | 7.0.2 | `web/package-lock.json` |
| Web | `3dmol` | 2.5.5 | `web/package-lock.json` |
<!-- /pinned-versions -->

DSSP is MDTraj's built-in `compute_dssp` (no separate package); scikit-learn is not used.
`server/tests/test_pinned_versions.py` fails if a pin is loosened, the lock files disagree with each
other or with this table, or an installed package differs from its lock.

To update a package:

- **API:** change its `==` pin in `server/pyproject.toml`, then `cd server && uv lock && uv sync --locked
  --extra pka --extra pymol`. To refresh everything: `uv lock --upgrade`.
- **pkasolver:** change `COMMIT` in `server/scripts/fetch_pkasolver.sh`, delete `server/.vendor/pkasolver`
  and rerun `./start.sh`.
- **Web:** `cd web && npm install <name>@<version>` (`.npmrc` saves it exactly and updates the lock).
- **MD engine:** change the pin in `md-engine/environment.yml`, rebuild the environment
  (`rm -rf md-engine/.conda-env && conda env create -p md-engine/.conda-env -f md-engine/environment.yml`),
  then rewrite the lock: `conda list --explicit --md5 -p md-engine/.conda-env` into
  `md-engine/conda-osx-arm64.lock`, keeping its three comment lines at the top.

Then update the table above and run the tests.

---

## 3. A first session: the trypsin example

The repository ships a small, real system in `examples/trypsin/`: bovine trypsin (223 residues) with the
inhibitor **benzamidine** (residue name `BEN`), from a published binding study (see
[Credits](#11-credits-and-licences)). The topology is `nowat_noCa.pdb` and the trajectory is
`I9R6-NATHAN_bennop-RND5870_4.filtered.dcd`: 1,000 frames, 100 ps apart (100 ns; the same run is also given as `.xtc`).

Two things to know about this run:

- **Water, ions and the structural calcium were removed** (hence "nowat_noCa"), so the water and ion tools
  (Ion–Water RDF, water density in the Viewer) have nothing to show here.
- **The benzamidine is not bound.** This is one of the binding simulations: the ligand starts in solution
  and diffuses around the protein, touching its surface in about a quarter of the frames but never settling
  in the S1 pocket. That makes the ligand numbers below (RMSD, contacts, interactions) those of a free
  ligand, which is a useful contrast: compare them with what a bound ligand would give (low, flat ligand
  RMSD and contacts present in most frames).

A good learning path:

1. **Analysis → Macromolecule.** What is this protein? (mass, charge, secondary structure,
   disulfides, binding site)
2. **Analysis → Ligand.** What is the ligand? (structure, properties, drug-likeness)
3. **Analysis → Motion (RMSD, RMSF) and Shape (Radius of Gyration).** Is the simulation stable, and which parts move?
4. **Analysis → Torsions (DSSP) and Motion (Clustering).** Does the structure change shape, and into which states?
5. **Analysis → Contacts (Interaction Map, Contact Map).** How does the ligand hold on?
6. Download the **?** script of a tool you used and run it yourself.

The numbers you should see for trypsin are listed with each tool below, so you can check your setup.

---

## 4. The "?" scripts: learning from the code

Every analysis tool, including the Macromolecule and Ligand pages, has a **?** button at its top right. Hover it to
see *"How was this data generated?"*; click it to download `verdantmol_<tool>.py`.

Each script:

- is **standalone**: it needs only the scientific packages listed in its header (for example `pip install mdtraj`);
- takes the same inputs and options as the tool through `argparse` (run it with `--help`);
- follows the app's own code as closely as possible, and the test suite checks that it **gives the same
  numbers as the app** on the trypsin example;
- is commented in short steps (two or three lines each) explaining **the science and the code**.

```bash
python verdantmol_rmsd.py --help
python verdantmol_rmsd.py --topology nowat_noCa.pdb --trajectory I9R6-NATHAN_bennop-RND5870_4.filtered.dcd --csv rmsd.csv
```

Ways to learn with them: change a cutoff and watch the result move; print an intermediate array; swap the
alignment atoms; compare two methods on your own system.

Keep the downloaded name (`verdantmol_prolif.py`, not `prolif.py`), so the script doesn't hide the
Python package of the same name.

---

## 5. Tool guide

For each tool: **what it measures**, **why it matters**, **inputs**, **how to read it**, **pitfalls**, the
**packages and functions it calls** (*Uses:*), and its **?** script, whose header repeats that list. Most tools share the **Stride** setting on the Analysis **Settings** page (use every Nth frame:
faster but coarser). Charts have **↓ CSV** and **↓ PNG** buttons.

The **Analysis** page has a column on the left, from the top: **How can I help?**, **Create master summary
file** and **Settings** (stride, ligand residue, loaded files). Beside it, the tabs **Motion**, **Shape**,
**Torsions**, **Contacts**, **Chemistry**, **Macromolecule** and **Ligand** run across the top; the chosen
tab's tools sit in a row of chips just below them (Macromolecule and Ligand are one page each).

### 5.1 Loading files

**Simulation Analysis → Open a run.** Choose a **Structure** (.pdb: atoms, residues, starting positions) and,
if you have one, a **Trajectory** (.dcd: positions over time) with **Browse…** or by pasting a path, then press
**Open →**. The last five runs you opened are listed for one-click reuse. **Reading options** holds the ligand
residue name, frame skipping and alignment; you can change the ligand later on the Analysis **Settings** page.
Tools that need a ligand, protein, nucleic acid, or water and ions are
greyed out when the system has none.

### 5.2 Macromolecule and Ligand

The last two tabs of the Analysis page.

Each page has a **↓ Download PDF summary** button. It saves one PDF in the same layout as the master summary
(section 5.3): a cover with the file names (never their folders), the date and the VerdantMol version, a
contents list, then one section per block of the page with its numbers, tables and drawings. The PDF uses the
page's current settings (the PROPKA pH; the ligand's net charge and RMSD stride). A block that fails on its own,
such as ligand pKa without pkasolver, is marked failed and the rest is still written. The Ligand tab, and so
its button, is greyed out when the system has no ligand.

#### Macromolecule page · ? → `verdantmol_macro.py`

A profile of the protein or nucleic acid. At the top is a **sequence map**: one square per residue, coloured by
secondary structure, outlined where it touches the ligand and underlined where it is in a disulfide. Click a
square for that residue's details. Under it are the views **Composition**, **Structure** and, for proteins,
**Protonation**, and a fold-away **full residue table and modifications**.

| Where | What it is | Trypsin |
| --- | --- | --- |
| **Composition** | Mass from average residue masses (one water per chain added back); **isoelectric point** and **net charge at pH 7.4** by Henderson–Hasselbalch with Stryer's textbook pKa values, disulfide cysteines left out; **hydropathy** (GRAVY, Kyte–Doolittle mean); how many of each residue | 23.31 kDa · pI 9.67 · +5.88 · GRAVY −0.06 |
| **Structure** | DSSP counts (helix / sheet / loop) on frame 0; average **radius of gyration**; **unusual backbone angles** (φ > 0°, frame 0) | 24 / 81 / 118 · 16.5 Å · 10.4 % |
| **Structure** | **Disulfide links**: cysteine SG pairs within 2.5 Å in frame 0, whatever the residue is named | 6 bonds, 1.97–2.09 Å |
| **Sequence map** | Residues with any atom within 4.5 Å of the ligand in frame 0 | none: in frame 0 the free ligand is 8.6 Å from the protein |
| **Protonation** | PROPKA 3 pKa at frame 0 and the last frame; charged or neutral at your solution pH | 39 groups, none change state |
| **Full residue table** | Number, name, letter, chain, kind, position; known modified residues (phosphoserine, acetyllysine…) | 224 (223 protein + ligand); no modifications |

*Uses:* MDTraj `compute_rg`, `compute_dssp`, `compute_phi`, `compute_neighbors` (binding site), `compute_distances` (disulfides); SciPy `optimize.brentq` (pI); PROPKA `propka.run.single`.

*Why it matters.* Charge and pI predict solubility and behaviour in a buffer; GRAVY hints at membrane or
aggregation tendency; outliers flag strained or mis-modelled backbone; protonation states decide which
residues carry charge in the simulation.

*Pitfalls.* Sequence-based pI and charge ignore the 3D environment; PROPKA's per-residue values include
it. Glycines legitimately sit at φ > 0°, so a few outliers are normal. "Frame 0" means the first
trajectory frame when a DCD is loaded.

#### Ligand page · ? → `verdantmol_ligand.py`

Bond orders are perceived from the ligand's 3D frame-0 geometry with RDKit; the net charge is tried as
0, +1, −1, +2, −2 unless you set it in the charge box under the drawing.

The left column stays in view with the drawing and identifiers; the right has one table of values and rule
checks, then fold-away **Ring skeleton**, **Protonation (pKa)** and **Movement during the run** sections.

- **2D structure** (↓ PNG), **SMILES** and **InChIKey** with copy buttons. Trypsin: `PXXJHWLDUBFPOL-UHFFFAOYSA-O`, charge +1.
- **Ring skeleton** (Bemis–Murcko scaffold and generic framework): the ring systems and linkers, the skeleton chemists compare compound series by.
- **Properties**: MW 121.16, heavy atoms 9, LogP −0.85, TPSA 51.6, HBD 2, HBA 0, Fsp³ 0,
  rotatable bonds 1, aromatic rings 1, molar refractivity 36.66, **LogS (ESOL)** −0.48,
  **QED** 0.369 (moderate drug-likeness; [Bickerton et al. 2012](https://pmc.ncbi.nlm.nih.gov/articles/PMC3524573/)),
  **SA score** 2.6 (easy to make; [Ertl & Schuffenhauer 2009](https://doi.org/10.1186/1758-2946-1-8)).
  ESOL is the published ESOL solubility equation with RDKit's LogP in place of the LogP it was fitted with,
  so it is an estimate.
  HBD/HBA use RDKit's definitions, not Lipinski's N + O counts (so benzamidine has 0 acceptors here).
  The QED and SA bands (low/moderate/high, easy/moderate/hard) are VerdantMol's own thresholds.
- **Rule of five**: 0 broken. **Filters**: Veber pass, Ghose fail (too
  small), PAINS pass, Brenk fail (imine alerts).
- **Movement during the run**: ligand RMSD from the PDB (heavy atoms, backbone-aligned, not symmetry corrected): min 6.16,
  max 79.5, mean 44.7 Å, because the ligand is free in this run (a bound ligand stays within 1–2 Å).
- **Protonation (pKa)**: **▶ Run** predicts a microstate pKa for each ionisable atom with
  pkasolver, a graph neural network trained on measured pKa values, and highlights the sites on the
  drawing (↓ CSV). Known limit: amidines such as benzamidine get no pKa, so trypsin's ligand shows none.

*Uses:* RDKit `rdDetermineBonds.DetermineBonds`, `Chem.MolToSmiles`, `Chem.MolToInchiKey`, `Crippen.MolLogP`/`MolMR`, `Descriptors.MolWt`, `Lipinski`, `rdMolDescriptors.CalcTPSA`, `QED.qed`, Contrib `sascorer`, `FilterCatalog` (PAINS, Brenk), `rdMolDraw2D`; MDTraj `superpose` for the RMSD; pkasolver `query.calculate_microstate_pka_values` for the pKa
(the script's `--pka` option).

*Pitfalls.* Wrong bond orders give wrong properties: if the drawing looks wrong, set the net charge.
Rules such as Ro5 describe typical oral drugs; they don't make a molecule good or bad.

### 5.3 Create master summary file

In the left column of the Analysis page. It runs many analyses in one go and gathers every chart into
**one PDF**, with a section per analysis, so a whole trajectory report is one click.

1. **Choose analyses.** Tick the ones you want (**Select all available** ticks every tool that fits the
   loaded system; greyed-out ones say why).
2. **Parameters.** Each ticked analysis shows the same settings, with the same defaults, as its own page.
   The session's files, stride and ligand apply unless an analysis's own settings change them. Settings
   are checked by the same rules as on each tool's page before anything runs; problems show in red.
3. **Output.** Pick where to save (type a path or **Browse…** and **Use this folder**) and a folder name
   (default `VerdantMol_summary_<date>_<time>`). Optionally also save the **CSV** data and each chart as
   its own **PNG**.

Everything goes into `<location>/<folder name>/`:

| File | What |
| --- | --- |
| `<folder name>.pdf` | Cover page with the system, settings and a contents list (✓/✗ and page per analysis), then one section per analysis: its settings, key numbers and every chart |
| `csv/NN_<tool>/` | The tables behind the charts (if ticked) |
| `png/NN_<tool>/` | Every chart as a PNG (if ticked) |
| `parameters.json` | Exactly what ran, with which settings, how long it took, and any error |

The analyses run one after another as a background job with a live progress list; you can switch tools
while it runs. **If one analysis fails, the others still run**: the PDF's section for it says what went
wrong, and the contents list marks it ✗. For Interaction Map you choose what goes in: the **map** (a static
picture of the ligand network, plus its table), the **plot** (ProLIF barcode and a frequency chart, plus
the frequency table), or **both** (default). The interactive HTML map stays on the tool page. Trypsin, all 17 analyses that fit at
stride 10: 27 pages in about two minutes; pKa Trajectory and the Contact Map take most of it.

*Uses:* each tool's own science function (same as its page), Matplotlib `Figure.savefig` for the charts and
`backends.backend_pdf.PdfPages` for the PDF. The **?** script `summary.py` shows the recipe on two tools
(RMSF and Rg).

### 5.4 Analysis: Motion and Shape

**Motion** holds RMSD, RMSF and Clustering; **Shape** holds Radius of Gyration, SASA and COM Distance.

| Tool · ? script | Measures | Main inputs | How to read it | Trypsin |
| --- | --- | --- | --- | --- |
| **RMSD** · `rmsd.py` | Distance of each frame's structure from a reference after superposition (Å) | what to compare with (starting structure, final frame, a picked frame), atoms, interchangeable ligand atoms | A plateau means the structure has settled; steady climbing means it is still changing | backbone mean 1.12, max 1.73 Å; free ligand up to 64 Å |
| **RMSF** · `rmsf.py` | How much each residue fluctuates around its average position (Å) | selection | Peaks are flexible loops and termini; low values are the rigid core | 0.34–2.95 Å (SER98, SER127, GLY128 most mobile) |
| **Radius of Gyration** · `rg.py` | Compactness (Å) | ligand | Flat = stable fold; rising = unfolding or opening | ≈ 16.4 Å |
| **SASA** · `sasa.py` | Solvent-accessible surface per residue or of the ligand (Å², Shrake–Rupley) | residue IDs, include ligand, buried surface | Falling ligand SASA means it is buried in the pocket | SER195 ≈ 64.5 Å² |
| **COM Distance** · `com.py` | Distance between the geometric centres (unweighted atom averages) of two groups (Å) | two groups | A growing protein–ligand distance can mean unbinding | protein–ligand mean 35.2 Å (15.4–58.6): the ligand wanders |

*Uses:*
- **RMSD**: `mdtraj.load`, `Trajectory.superpose` (Kabsch fit), `Topology.select`; NumPy `linalg.svd` for the refit; RDKit `rdDetermineBonds.DetermineBonds`, `Chem.CanonicalRankAtoms`, `Mol.GetSubstructMatches` for symmetry.
- **RMSF**: `mdtraj.load`, `Trajectory.superpose`; NumPy mean and sqrt.
- **Radius of Gyration**: `mdtraj.compute_rg` and mass-weighted NumPy sums.
- **SASA**: `mdtraj.shrake_rupley` (mode `residue`).
- **COM Distance**: `mdtraj.load`, `Topology.select`; NumPy mean and `linalg.norm`.

*Pitfalls.* RMSD depends on what you align on and what you measure, so always report both. A symmetric
ligand can look as if it moved when it only flipped: tick **Count interchangeable ligand atoms as the same** (RDKit finds the
equivalent atom orderings and the smallest RMSD is kept). With it on you get an overlay of corrected and
uncorrected ligand RMSD, separate charts for each, and a chart of **which mapping won each frame**
(0 = identity), with a per-frame CSV. Corrected and uncorrected are the same measurement (backbone-aligned,
no refit of the ligand), so the corrected curve is never above the uncorrected one. In a periodic box the
ligand is first moved to its image nearest where it started, so a free ligand is not counted as far away
just because it crossed the box edge. On this run the benzamidine is free, so both curves reach ~64 Å
(about half the box) and differ by at most 0.3 Å.

*Periodic images.* Simulations run in a repeating box, and a molecule that drifts out of one side comes back
in the other. Before RMSD, COM distance, SASA, clustering, the Viewer and the density map, VerdantMol moves
every non-protein molecule (ligand, ions, water), whole, to its copy nearest the protein's centre. Without
this a free ligand would jump across the box between frames. The "?" scripts do the same
(`image_near_protein`).

- **Clustering** · `cluster.py`: groups similar frames. Frames are aligned on Cα, projected onto their two
  main principal components (PCA), then grouped by **k-means** or **Ward hierarchical** clustering. Each
  cluster has a population and a *representative* frame (nearest its centre) that you can export as PDB
  or DCD. Trypsin: PC1 24.4 %, PC2 8.4 % of the variance. *Pitfall:* k-means labels are arbitrary, so
  compare populations, not cluster numbers. *Uses:* `Trajectory.superpose`; NumPy `linalg.svd` (PCA); SciPy `cluster.vq.kmeans2` or `cluster.hierarchy.linkage` (Ward) + `fcluster`.
  - **Compare clusters**: choose a metric (backbone or ligand RMSD, ligand or residue-set SASA,
    macromolecule or ligand Rg, COM distance, **RMSD to typical frame** = each frame's Cα RMSD to its own
    cluster's representative) and see its distribution in each cluster.

### 5.5 Analysis: Torsions

- **DSSP** · `dssp.py`: secondary structure (helix, strand, coil) per residue per frame, as a heatmap.
  Trypsin is a β-rich protease: H 9.1 %, E 35.0 %, C 55.9 %. *Uses:* `mdtraj.compute_dssp` (simplified).
- **Phi/Psi** · `phipsi.py` and **Chi Analysis** · `chi.py`: backbone (φ, ψ) and side-chain (χ1–χ5)
  dihedral distributions for chosen residues, as histograms with a circular KDE. A side-chain rotamer
  flip shows up as a new peak. *Uses:* `mdtraj.compute_phi`, `compute_psi`; NumPy `histogram` and a wrapped-Gaussian KDE (Phi/Psi); `mdtraj.compute_chi1` … `compute_chi5`; NumPy `histogram` and KDE (Chi).
- **Dihedral** · `dihedral.py` and **Angle** · `angle.py`: any 4-atom dihedral or 3-atom angle over time.
  Pick atoms by clicking the **2D ligand drawing** (atoms labelled with their PDB names), with the atom
  chips, or under **Type selections** (one MDTraj selection per atom). Dihedral atoms must be bonded in
  the order 1–2–3–4. Degrees or radians. *Uses:* `mdtraj.compute_dihedrals` (Dihedral), `mdtraj.compute_angles` (Angle); RDKit drawing for the atom picker.
- **Ramachandran Plot** · `rama.py`: φ/ψ of every residue against the allowed regions. *Uses:* `mdtraj.compute_phi`, `compute_psi`.

### 5.6 Analysis: Contacts

- **Contact Map** · `contacts.py`: how often each residue pair, or residue–ligand pair, is in contact over
  the trajectory. Coordinates are first wrapped into the periodic box, because MDTraj's neighbour list
  misses pairs whose atoms sit outside it. *Uses:* `mdtraj.compute_neighborlist`; NumPy counting.
- **Native Contacts** · `native.py`: the fraction **Q(t)** of the reference frame's Cα contacts (within
  8 Å, |i − j| ≥ 3) still formed at each frame, with a hard cutoff. This is a simple Cα variant, not the
  smooth all-heavy-atom Q of [Best, Hummer & Eaton 2013](https://pmc.ncbi.nlm.nih.gov/articles/PMC3816414/), so its values are not directly comparable. Q near 1 = the native fold is kept. Trypsin: 690 contacts,
  Q mean 0.90. *Uses:* `mdtraj.compute_distances`; NumPy `triu_indices`.
- **Interaction Map · ProLIF** · `prolif.py`: ProLIF's interaction fingerprint between ligand and protein
  for every frame (H-bond donor or acceptor, ionic, cation–π, π-stacking, hydrophobic, van der Waals…).
  Interactions present in at least the **minimum share of frames** of frames are drawn as an interactive
  ligand network (HTML), a per-frame barcode (PNG) or both, plus a CSV table. VerdantMol pins
  **ProLIF 2.2.3**; how each interaction is defined (distance and angle cutoffs) is in the
  [ProLIF 2.2.3 interaction docs](https://prolif.readthedocs.io/en/v2.2.3/source/modules/interaction-fingerprint.html#module-prolif.interactions.interactions). Trypsin: the free benzamidine only
  makes brief visits, so nothing passes the default 30 % threshold; set it to 0 to see them. The most
  frequent are salt bridges from its amidinium to **ASP53** (9 %), **ASP133** (7 %) and **GLU59** (7 %).
  In a bound complex you would instead see ASP189 of the S1 pocket near 100 %. About 12 minutes at
  stride 1 on 1,000 frames; use stride 10 to explore. *Uses:* MDAnalysis `Universe`, `AtomGroup.guess_bonds`, `transformations.unwrap`; ProLIF `Fingerprint.run`, `to_dataframe`, `Molecule.from_mda`, `LigNetwork.from_fingerprint`, `plot_barcode`.
- **Ion–Water RDF** · `rdf.py`: radial distribution function g(r) of water oxygens around ions, and the
  coordination number. Needs ions and water, so it has nothing to show on the bundled trypsin run (both
  were removed); use a solvated trajectory. For Cl⁻ in water, expect a first peak near 3.2 Å and about
  6–7 waters in the first shell. *Uses:* `mdtraj.compute_distances` (minimum image); NumPy `histogram`, `cumsum`.

### 5.7 Analysis: Chemistry

- **pKa Trajectory** · `pkatraj.py`: PROPKA pKa of each titratable residue (ASP, GLU, HIS, LYS, CYS, TYR)
  in every (strided) frame, as a heatmap centred on your pH (red = acidic, blue = basic). Trypsin:
  37 residues × 1,000 frames (all 12 cysteines are in disulfides, so they don't titrate). Look for residues
  whose pKa crosses the pH: their protonation state may be wrong in a fixed-charge simulation. *Uses:* PROPKA `propka.run.single` on each frame (written with MDTraj `Trajectory.save`).
- **Valence Check** · `valence.py`: atoms with more bonds than their element allows (a five-bonded
  carbon, an over-protonated nitrogen): a quick sanity check of a prepared structure. Trypsin: no errors. *Uses:* RDKit `Chem.MolFromPDBBlock` (proximity bonding), `Bond.GetBondTypeAsDouble`.

### 5.8 Viewer

A 3D view of the loaded system: the protein as a rainbow cartoon (N- to C-terminus), the ligand as green
sticks, and ions (if any) as small spheres. Water is hidden. Every frame is superposed on the first by its backbone,
so you see internal motion rather than tumbling.

- **Playback**: ▶/❚❚, ⏮ ⏭, and a frame slider. Keys: → next frame, ← previous, Space play/pause.
- **Drawing style** (menu on the floating toolbar): Cartoon, Stick, Sphere, Line or Surface for the macromolecule.
- **Inspect**: hover an atom for its residue and name; click it for residue, chain, atom, element, serial
  and B-factor.
- **📷 Picture**: the current view, named from the PDB and the frame number.
- **Selections** (button beside the view): type a selection and press **Show** to make a named object with its own representation
  (stick, sphere, line, cartoon, surface) and colour; tick it to show or hide it. Two selection languages:
  **MDTraj** (`resname BEN`, `protein and resid 188 to 195`; it has no distance-based `around`) and
  **PyMOL>** (`byres (resn BEN around 4.5) and polymer`, `resi 189-195`). Selections are evaluated on
  frame 0: on the bundled run that PyMOL example selects nothing, because the free ligand is 8.6 Å from the
  protein there; `around 10` picks the 7 atoms of the nearest residue.
- **Sequence**: unfold it under the view for the one-letter sequence; click a residue to make it a selection.
- **📏 Measure**: click two atoms for a distance (Å) or three for an angle (°); a fourth click starts again.
  Measurements follow the atoms as frames play.
- **Overlay** (another structure, PyMOL): give the path of another PDB and pick a method: `align` (pairs residues by
  sequence, then fits), `super` (structure only, for unrelated sequences) or `cealign` (Combinatorial
  Extension, for distant homologues). The moved structure appears as a violet cartoon with its RMSD and atom
  count (↓ PDB). Aligning the bundled `nowat_noCa.pdb` onto the trajectory's frame 0 gives
  0.73 Å over 2,456 atoms (`align`) or 0.98 Å over 216 Cα (`cealign`): the two structures are close but
  not identical. PyMOL's `align`/`super` reject outliers in
  cycles, so their RMSD covers the atoms they kept, not every atom. "?" script: `align.py`.
- **Density**: where water oxygens (or the ligand) sit over the run. Each 1 Å voxel around the
  protein gets the fraction of frames that hold an atom of the group; the map is smoothed with a 1 Å Gaussian
  and scaled so its peak is 1, then drawn as a cyan isosurface. Low isovalues (≈0.3) show bulk water hugging
  the protein; high ones (0.7+) keep only ordered water sites. ↓ .cube opens in PyMOL or VMD. The bundled
  trypsin run has no water; for its free ligand the raw peak occupancy is only 0.04 (every 5th frame),
  because it never stays in one place. A bound ligand gives a compact blob near 1. "?" script:
  `volmap.py`.

*Uses:* MDTraj `load`, `Trajectory.superpose`, `atom_slice`, `save_pdb`, `Topology.select` on the server
(one frame per request); PyMOL `cmd.read_pdbstr`, `cmd.iterate` (PyMOL selections), `cmd.align`/`super`/
`cealign`, `cmd.get_pdbstr`; NumPy and SciPy `ndimage.gaussian_filter` for the density; 3Dmol.js
`createViewer`, `addModel`, `setStyle`, `addStyle`, `addSurface`, `addCylinder`, `addVolumetricData`,
`setClickable`, `setHoverable`, `pngURI` in the browser.

### 5.9 MD Setup

Build an OpenMM system from a PDB, test it, run it and download the results. Outputs land in
`~/VerdantMol_outputs`. Needs the MD engine (its conda environment).

### 5.10 File Converter

- **MDConvert**: convert a trajectory between DCD, XTC, TRR, GRO, NetCDF, MDCRD, HDF5, PDB, LAMMPS dump
  and XYZ (via MDTraj). Three steps: what to read (frame range, keep one frame in every N, optional atom
  selection), which format (searchable list), then name and save.
- **CatDCD**: join, slice and strip DCD files.

### 5.11 How can I help? (assistant)

**Analysis → How can I help?** Describe what you want to learn ("Does the ligand stay in the pocket?") and
get up to four suggested tools, each with a one-line reason, an **Open** button, and a button that ticks the
suggested analyses in **Create master summary file**. It only suggests: nothing runs until you open a tool and
press its own Run button. The assistant is told the tool list (what each tool is for and what it needs) and a
one-line description of the loaded system (residue counts, ligand names, water/ions yes or no, frame count),
never file names, paths or coordinates. Tools that don't fit the system (e.g. ProLIF without a ligand) are
removed from its choices, and any tool name it makes up is dropped before you see it.

Choose who answers under **Who answers**:

| Option | Leaves this computer? | Setup |
| --- | --- | --- |
| **Built-in rules** (default) | No | None. Keyword rules, no AI; predictable but literal. |
| **Local AI model** | No | Once: `VERDANTMOL_ASSISTANT=1 ./start.sh` builds the optional runtime ([llama-cpp-python](https://github.com/abetlen/llama-cpp-python), a few minutes; needs a C compiler, e.g. Xcode command line tools). Then **Download the model** in the app: [Gemma 4 E2B instruct](https://huggingface.co/google/gemma-4-E2B-it), 4-bit GGUF, 2.84 GB, Apache 2.0, saved to `~/.cache/verdantmol/models` (outside the repository) and checked against its SHA-256. Works offline afterwards; needs about 3 GB of free memory while answering, and an answer takes about 20 s. |
| **Your own model server** | Only if its address is not on this computer | Any OpenAI-compatible server: [Ollama](https://ollama.com/) (`http://localhost:11434/v1`), Docker Model Runner (`http://localhost:12434/engines/v1`), LM Studio… Enter the address and the model name it uses. |
| **Claude (API key)** | Yes, to Anthropic | Your own key from the [Anthropic Console](https://console.anthropic.com/settings/keys). Usage is billed to your account. |
| **Gemini (API key)** | Yes, to Google | A free key from [Google AI Studio](https://aistudio.google.com/apikey). On the free tier Google may use what you send to improve its products. |

**Setting up the local model (Gemma), step by step**

1. Stop VerdantMol (Ctrl-C), then start it once with the optional runtime:
   `VERDANTMOL_ASSISTANT=1 ./start.sh`. The first time this builds llama-cpp-python (about 1–2 minutes on an
   Apple M2; needs a C compiler, e.g. `xcode-select --install`). Later runs of plain `./start.sh` keep it.
2. Load a system, open **Analysis → How can I help?**, and under **Who answers** pick **Local AI model**.
3. Tick **I agree to download 2.84 GB from Hugging Face** and press **Download the model**. The panel shows
   the file (`gemma-4-E2B-it-Q4_0.gguf` from `ggml-org/gemma-4-E2B-it-GGUF`, pinned to one commit), its
   licence ([Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0); Google released Gemma 4 under it) and
   where it goes: `~/.cache/verdantmol/models` (change with `VERDANTMOL_MODELS`). A file whose SHA-256 doesn't
   match is deleted. **Cancel** stops the download.
4. When it says **Ready**, ask a question. Answers take about 20 s, on the CPU (see Known limitations), and
   are marked "AI suggestion: may be wrong · answered on this computer".
5. To remove it, press **Delete the model** in the same panel (or delete the file in that folder).

Nothing is downloaded until you press the button, and the model is never part of the repository. Without
it, **Built-in rules** still work.

The panel says on screen whether a question will leave the computer, and **See exactly what will be sent**
shows the full text. API keys are kept only in `~/.config/verdantmol/assistant.json` (readable by you only),
never in the repository or the logs, and the app shows only their last four characters. You can also set
`ANTHROPIC_API_KEY` or `GEMINI_API_KEY` in the environment instead. *Uses:* llama-cpp-python `Llama`,
`create_chat_completion` with a JSON-schema grammar (local model); httpx for the API providers.

---

## 6. Outputs and files

- Downloads (CSV, PNG, HTML, scripts) go to your browser's download folder.
- Files the server writes (converted trajectories, exported cluster frames, MD runs) go to
  `~/VerdantMol_outputs` (or `VERDANTMOL_OUTPUTS`).
- A master summary goes wherever you choose (default `~/VerdantMol_outputs`), in its own folder (section 5.3).

---

## 7. Troubleshooting

| Symptom | Fix |
| --- | --- |
| `VerdantMol needs 'uv'` or `'npm'` | Install it (section 2.2) and run `./start.sh` again. |
| "conda not found: MD Setup will be unavailable" | Install Miniforge, or set `ENGINE_PYTHON` to an existing OpenMM environment. |
| `Address already in use` | Another program has the port: `WEB_PORT=… API_PORT=… ENGINE_PORT=… ./start.sh`. |
| "No session loaded" after reloading the page | The loaded files are kept in the page; load them again. |
| A tool is greyed out | The system lacks what it needs (a ligand, protein or nucleic acid). |
| The ligand drawing or properties look wrong | Bond orders depend on the net charge: set it in the charge box under the drawing. |
| Interaction Map reports a "fragmented residue" | Residues must be whole in the PDB. VerdantMol guesses bonds on the PDB and unwraps the trajectory, so check the PDB itself. |
| A **?** button is missing after an update | Reload the page; the list of scripts is read once per page load. |
| A downloaded script fails with `ImportError` | Install the packages named in its header, and keep its downloaded name. |
| Ligand pKa says pkasolver is not installed | Run `cd server && sh scripts/fetch_pkasolver.sh && uv sync --locked --extra pka --extra pymol`, then restart. |
| Analyses are slow | Raise **Stride** on the Analysis **Settings** page. ProLIF and pKa Trajectory are the slowest. |

---

## 8. Known limitations

VerdantMol is a beta. These are the things we know about; please report anything else.

**Platforms**

- **Tested only on macOS (Apple silicon).** A fresh install from a clean copy with `./start.sh` works there.
- **Linux is partly tested.** A clean Ubuntu 24.04 install on ARM64 works end to end, without PyMOL (it has no
  Linux ARM64 build); on x86-64 only the install steps were checked. See [linux/README.md](../linux/README.md).
- **Windows is not supported yet.** `start.sh` is a bash script that also uses `lsof` and `pgrep`, and expects
  the MD engine's Python at `.conda-env/bin/python` (on Windows it is `.conda-env\python.exe`). The web app
  splits file paths on `/`, so folder breadcrumbs and file names would be wrong with `C:\` paths, and
  "Reveal" for a master summary calls `xdg-open`. WSL2 (Linux on Windows) is the most likely way to run it today.
- **CatDCD binaries.** The bundled VMD CatDCD binaries are old: the macOS ones are 32-bit Intel and PowerPC,
  which current macOS cannot run, so on a Mac the built-in Python engine (MDTraj) is used instead. The
  Linux x86-64 binary is from 2008 and untested.
- **Ligand pKa needs `git` at first run**, to download pkasolver. Without it (or offline) everything else
  still starts, and the Ligand page says pkasolver is missing.

**Science and data**

- **Nucleic-acid support (P-based RMSF and clustering) is untested on real trajectories.**
- **Ion–Water RDF and water density** were checked only on synthetic boxes, because the trypsin run has no
  water or ions. The g(r) curve agrees with MDAnalysis `InterRDF`. The automatic first-peak search takes
  the first local maximum above g = 1, so noisy data with counts at unphysically short distances can fool it.
- **The trypsin example trajectory is awkward on purpose**: the benzamidine is free (unbound), and the
  stored frames were wrapped in a way that makes the ligand jump about 70 Å in roughly 160 of the 1,000
  frames. VerdantMol moves it to its nearest periodic image, but the free-ligand RMSD curve still looks
  jumpy. That is the data, not the code.
- **Periodic boxes must be rectangular** for the image handling (ligand imaging, contact-map wrapping).
  Triclinic boxes (truncated octahedron, rhombic dodecahedron) are not re-imaged.
- **"COM Distance" uses geometric centres**, not mass-weighted centres of mass. On trypsin the two differ by
  up to 0.3 Å (0.09 Å on average).
- **RMSD against "the starting structure"** uses the trajectory's first frame when a trajectory is loaded, not the PDB's own
  coordinates (they can differ by box wrapping).
- **DSSP is MDTraj's simplified DSSP** (H, E, C). Other DSSP implementations differ by a few percent:
  on trypsin MDAnalysis's DSSP agrees on 96.8 % of residue-frames.
- **Clustering** runs k-means or Ward on the first two principal components only, so it sees only the
  largest motions.

**How can I help? (assistant)**

- **Its suggestions can be wrong.** Built-in rules only match words, and the small local model (Gemma 4 E2B)
  is good at matching a goal to the tool list but weak at deeper reasoning; read each tool's own description.
- **The local model is a 2.84 GB download** plus a runtime that is compiled on install. It runs on the CPU
  in a separate process, and an answer takes about 20 s on an Apple M2 (the first one after starting, about
  50 s); it stops after 120 s. The GPU is
  off by default because llama.cpp 0.3.38's Metal backend aborted on this model on an M2 (missing kernel);
  `VERDANTMOL_ASSISTANT_GPU=1` tries it anyway, and a crash then only ends that answer, not VerdantMol.
- **API keys are stored unencrypted** in your config folder (owner-only permissions), like most command-line
  tools do. Remove a key from the panel at any time.

**Checked against reference packages** (trypsin example, all 1,000 frames unless noted): backbone RMSD,
Cα RMSF, Rg, SASA (stride 10), φ/ψ and the Ramachandran plot, residue–residue and ligand–residue contact maps
and the centre distance all match direct MDTraj and MDAnalysis calls to within rounding (≤ 0.002 Å,
≤ 0.05° for angles). Mass-weighted Rg differs from MDAnalysis by ≤ 0.006 Å (slightly different atomic mass tables). The
uncorrected ligand RMSD differs from MDAnalysis in frames where the ligand crossed the box edge, because
VerdantMol first moves it to its nearest image and MDAnalysis does not.

---

## 9. For developers

```bash
cd server && uv run pytest && uv run ruff check . && uv run ruff format --check .
cd web && npx tsc -b && npx biome check src
```

- Science lives in `server/verdantmol_api/science/`, HTTP endpoints in `server/verdantmol_api/endpoints/`;
  long jobs run through `/api/tasks/{tool}`.
- How-scripts live in `server/verdantmol_api/how_scripts/<tool>.py`. A new script is picked up by the
  **?** button automatically; add a test that it matches the app (see `tests/test_how_scripts.py`).
  Each script starts with `parse_args()` right after its imports and constants and ends with `main()`;
  every function has a docstring (summary, `Args:` with type and units, `Returns:`, any caveat), and
  comments stay short (at most three lines per block). Tests enforce all of this.
- Web tools live in `web/src/screens/simulation/tools/`; the tool catalog is in `AnalysisScreen.tsx`, and each
  tool is drawn inside `web/src/ui/ToolLayout.tsx` (settings on the left, results on the right).
- Master summary: `server/verdantmol_api/summary/` (`catalog.py` maps each tool to its request model and
  science call, `figures.py` draws its charts, `report.py` runs them and lays out the PDF) and
  `web/src/screens/simulation/summary/` (`forms.tsx` holds each tool's parameter form). A new analysis
  tool joins the summary with one entry in each of `catalog.py`, `figures.py` and `forms.tsx`.
- Assistant: `server/verdantmol_api/assistant/` (`guide.py` describes every tool for it; a new tool needs
  an entry there too, which `tests/test_assistant.py` checks). AI models are mocked in the tests.

---

## 10. Glossary

| Term | Meaning |
| --- | --- |
| **Topology / trajectory** | The atoms and their connections (PDB) / their coordinates over time (DCD, XTC…). |
| **Frame, stride** | One snapshot of the trajectory / using every Nth snapshot. |
| **Å, nm** | Ångström (0.1 nm), the usual unit of atomic distance. MDTraj works in nm; VerdantMol reports Å. |
| **Backbone, Cα** | The repeating N–Cα–C(=O) chain of a protein / its central carbon. |
| **Superposition (Kabsch)** | Rotating and translating one structure onto another to remove overall motion before comparing. |
| **RMSD / RMSF** | Average distance between two structures / average fluctuation of each atom over time. |
| **Radius of gyration (Rg)** | Root-mean-square distance of atoms from their centre: a measure of compactness. |
| **SASA** | Surface area that a water-sized probe (1.4 Å) can touch. |
| **DSSP** | Standard method assigning helix, strand or coil from backbone hydrogen bonds. |
| **φ, ψ, χ** | Backbone and side-chain dihedral angles; they define secondary structure and rotamers. |
| **PCA** | Principal component analysis: finds the directions of largest motion. |
| **k-means / Ward** | Clustering by nearest centre / by merging the closest groups step by step. |
| **Q (native contacts)** | Fraction of the reference structure's contacts that are still formed. |
| **Interaction fingerprint** | A per-frame on/off record of each ligand–residue interaction type. |
| **pKa, pI** | pH at which a group is half protonated / pH at which the whole protein has zero net charge. |
| **Henderson–Hasselbalch** | Links pH, pKa and the charged fraction of a group. |
| **PROPKA** | Predicts pKa values from the 3D structure. |
| **GRAVY** | Average Kyte–Doolittle hydropathy; negative means hydrophilic. |
| **Disulfide (CYX)** | A covalent S–S bond between two cysteines; Amber names these residues CYX. |
| **Bond-order perception** | Working out single, double and aromatic bonds from 3D coordinates and the net charge. |
| **SMILES, InChIKey** | Text notation of a molecule / a hashed, searchable identifier. |
| **LogP, TPSA, HBD, HBA** | Lipophilicity, polar surface area, H-bond donors, H-bond acceptors. |
| **QED, SA score** | Drug-likeness (0–1) / synthetic accessibility (1 easy to 10 hard). |
| **RDF, g(r)** | How the density of one atom type varies with distance from another. |

---

## 11. Credits and licences

Bundled data and third-party files:

- `examples/trypsin/`: the trypsin–benzamidine sample system used throughout this README, from
  *Molecular dynamics dataset of Trypsin-Benzamidine* by Nuria Plattner, Ignasi Buch, Toni Giorgino,
  Gianni De Fabritiis and Frank Noé (Zenodo, 2023), DOI
  [10.5281/zenodo.8249902](https://doi.org/10.5281/zenodo.8249902), licensed under
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The files here are modified from that release: a
  1,000-frame extract with the water and ions removed. If you use the data, cite the dataset and its
  two papers: Plattner & Noé, *Nat. Commun.* 6, 7653 (2015),
  [doi:10.1038/ncomms8653](https://doi.org/10.1038/ncomms8653); and Buch, Giorgino & De Fabritiis,
  *PNAS* 108, 10184–10189 (2011), [doi:10.1073/pnas.1103547108](https://doi.org/10.1073/pnas.1103547108).
- `server/verdantmol_api/bin/catdcd-4.0b/`: CatDCD 4.0b binaries for macOS and Linux x86-64 from VMD
  (Theoretical and Computational Biophysics Group, UIUC), under the University of Illinois Open Source
  License (see the `LICENSE` file in that folder).
- `web/public/logo.svg`: the VerdantMol logo.

It stands on open-source scientific software. Please cite the packages you use in published work, and see
each project's own licence:

- **MDTraj** (trajectory analysis, DSSP, SASA) and **MDAnalysis** (used by ProLIF)
- **RDKit** (chemistry, drawings, descriptors, QED, SA score, filters)
- **ProLIF 2.2.3** (interaction fingerprints; pinned, [interaction definitions](https://prolif.readthedocs.io/en/v2.2.3/source/modules/interaction-fingerprint.html#module-prolif.interactions.interactions)), **PROPKA 3** (protein pKa) and **pkasolver** (ligand pKa; MIT)
- **PyMOL** open-source (Viewer selections and alignment), installed as `pymol-open-source-whl`
- **NumPy** and **SciPy** (PCA, clustering, statistics); **OpenMM** and **AmberTools** (MD Setup)
- **3Dmol.js** (the 3D viewer; BSD)
- **FastAPI**, **React**, **Vite** and **Tailwind CSS** (the app itself)

The methods are the standard ones implemented in these packages; their documentation
([MDTraj](https://www.mdtraj.org/), [RDKit](https://www.rdkit.org/docs/), [MDAnalysis](https://docs.mdanalysis.org/),
[ProLIF 2.2.3](https://prolif.readthedocs.io/en/v2.2.3/), [PROPKA](https://propka.readthedocs.io/)) describes each one and
its original publication.

VerdantMol is released under the GNU General Public License v3.0; see [LICENSE](../LICENSE).
