<img src="docs/images/logo-square-500.png" alt="VerdantMol logo" width="80">

# VerdantMol

**Molecules, made workable.** VerdantMol is a local workbench for molecular dynamics (MD). It lets you
set up OpenMM simulations, analyse trajectories and convert trajectory files, all on your own machine.
Nothing is uploaded anywhere.

It is built to be **useful** (real analyses you can export and build on) and **educational**. Every
analysis tool has a **?** box that downloads a short, commented Python script reproducing exactly how
its numbers were made, so you can read, run and change the method yourself.

---

![VerdantMol start page: the logo, the tagline "Molecules, made workable." and a green "Select a module" button on a dark background](docs/images/landing.png)

## Contents

1. [Quick start](#1-quick-start)
2. [Installation in detail](#2-installation-in-detail)
3. [A first session: the trypsin example](#3-a-first-session-the-trypsin-example)
4. [The "?" scripts: learning from the code](#4-the--scripts-learning-from-the-code)
5. [Tool guide](#5-tool-guide)
6. [Outputs and files](#6-outputs-and-files)
7. [Troubleshooting](#7-troubleshooting)
8. [For developers](#8-for-developers)
9. [Glossary](#9-glossary)
10. [Credits and licences](#10-credits-and-licences)

---

## 1. Quick start

You need macOS or Linux with [uv](https://docs.astral.sh/uv/), [Node.js](https://nodejs.org/) (current
LTS) and, for MD Setup only, [conda](https://docs.conda.io/) (Miniforge works well).

```bash
git clone <this repository> verdant_mol
cd verdant_mol
./start.sh
```

Then open **http://localhost:5273**. Go to **Simulation Analysis**, click **Trypsin example**, mark
`TRYPSIN.pdb` as the topology (**→ PDB**) and `SmallTRYPSIN.dcd` as the trajectory (**→ DCD**), and press
**Load →**.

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
| **uv** | Creates the API's Python 3.11–3.12 environment and installs its packages | `brew install uv` |
| **Node.js + npm** | Runs the web app | `brew install node` |
| **conda** (optional) | Creates the MD engine's environment (OpenMM, AmberTools) | `brew install --cask miniforge` |

Without conda everything except MD Setup works; `start.sh` says so and carries on.

### 2.3 First run

```bash
./start.sh
```

On the first run it:

1. runs `uv sync` in `server/` (Python packages: mdtraj, numpy, scipy, rdkit, prolif, MDAnalysis,
   propka, fastapi and so on, plus open-source PyMOL as the `pymol` extra);
2. fetches **pkasolver** (ligand pKa; not on PyPI) into `server/.vendor/` at a pinned commit with
   `server/scripts/fetch_pkasolver.sh` (needs `git`), and installs it with PyTorch as the `pka` extra;
3. runs `npm install` in `web/`;
4. creates the MD engine's conda environment in `md-engine/.conda-env` from
   `md-engine/environment.yml` (several minutes, once).

Later runs start in a few seconds.

### 2.4 Options

| Variable | Default | Meaning |
| --- | --- | --- |
| `WEB_PORT` | 5273 | Port for the web app |
| `API_PORT` | 8100 | Port for the analysis API |
| `ENGINE_PORT` | 8193 | Port for the MD engine |
| `ENGINE_PYTHON` | `md-engine/.conda-env/bin/python` | Use the Python of an OpenMM environment you already have |
| `VERDANTMOL_OUTPUTS` | `~/VerdantMol_outputs` | Where converted files, cluster frames and MD runs are written |

Example: `WEB_PORT=6000 API_PORT=6100 ./start.sh`.

### 2.5 Running the parts by hand

```bash
# API
cd server && uv run --extra pka --extra pymol uvicorn verdantmol_api.main:app --host 127.0.0.1 --port 8100
# Web (another terminal)
cd web && VERDANTMOL_API=http://127.0.0.1:8100 npx vite --port 5273
# MD engine (optional)
cd md-engine && .conda-env/bin/python -m uvicorn server:app --host 127.0.0.1 --port 8193
```

---

## 3. A first session: the trypsin example

The repository ships a small, real system in `examples/trypsin/`: bovine trypsin (223 residues) with the
inhibitor **benzamidine** (residue name `LIG`), in water with 8 chloride ions, and a short 225-frame
trajectory (`SmallTRYPSIN.dcd`). `examples/dna/1BNA.pdb` is the Dickerson DNA dodecamer, for the
nucleic-acid tools.

A good learning path:

1. **System information → Macromolecule.** What is this protein? (mass, charge, secondary structure,
   disulfides, binding site)
2. **System information → Ligand.** What is the ligand? (structure, properties, drug-likeness)
3. **Analysis → RMSD, RMSF, Radius of Gyration.** Is the simulation stable, and which parts move?
4. **Analysis → DSSP, Clustering.** Does the structure change shape, and into which states?
5. **Analysis → Interaction Map, Contact Map.** How does the ligand hold on?
6. Download the **?** script of a tool you used and run it yourself.

The numbers you should see for trypsin are listed with each tool below, so you can check your setup.

---

## 4. The "?" scripts: learning from the code

Every analysis tool, and both System information pages, has a **?** button at its top right. Hover it to
see *"How was this data generated?"*; click it to download `verdantmol_<tool>.py`.

Each script:

- is **standalone**: it needs only the scientific packages listed in its header (for example `pip install mdtraj`);
- takes the same inputs and options as the tool through `argparse` (run it with `--help`);
- follows the app's own code as closely as possible, and the test suite checks that it **gives the same
  numbers as the app** on the trypsin example;
- is commented in short steps (two or three lines each) explaining **the science and the code**.

```bash
python verdantmol_rmsd.py --help
python verdantmol_rmsd.py --topology TRYPSIN.pdb --trajectory SmallTRYPSIN.dcd --csv rmsd.csv
```

Ways to learn with them: change a cutoff and watch the result move; print an intermediate array; swap the
alignment atoms; compare two methods on your own system.

Keep the downloaded name (`verdantmol_prolif.py`, not `prolif.py`), so the script doesn't hide the
Python package of the same name.

---

## 5. Tool guide

For each tool: **what it measures**, **why it matters**, **inputs**, **how to read it**, **pitfalls**, the
**packages and functions it calls** (*Uses:*), and its **?** script, whose header repeats that list. Most tools share the **Stride** setting in the Analysis sidebar (use every Nth frame:
faster but coarser). Charts have **↓ CSV** and **↓ PNG** buttons.

### 5.1 Loading files

**Simulation Analysis → Load files.** Browse your disk, mark one file **→ PDB** (topology: atoms,
residues, starting structure) and optionally one **→ DCD** (trajectory: coordinates over time), then
**Load →**. The ligand is detected automatically (a residue that is not protein, nucleic acid, water or
an ion); you can change it in the Analysis sidebar. Tools that need a ligand, protein or nucleic acid are
greyed out when the system has none.

### 5.2 System information

#### Macromolecule page · ? → `verdantmol_macro.py`

A profile of the protein or nucleic acid.

| Section | What it is | Trypsin |
| --- | --- | --- |
| **Global summary** | Mass from average residue masses (one water per chain added back); **pI** and **net charge at pH 7.4** by Henderson–Hasselbalch with Stryer's textbook pKa values, disulfide cysteines left out; **GRAVY** (Kyte–Doolittle mean hydropathy); average **Rg**; **Ramachandran outliers** (φ > 0°, frame 0) | 23.31 kDa · pI 9.67 · +5.88 · GRAVY −0.06 · Rg 16.4 Å · 10.4 % |
| **All non-solvent residues** | Index, number, names, chain, type | 224 (223 protein + ligand) |
| **Post-translational modifications** | Known modified-residue names (phosphoserine, acetyllysine…) | none |
| **Secondary structure** | DSSP on frame 0: helix / sheet / loop along the sequence | 22 / 75 / 126 |
| **Disulfide bonds** | Cysteine SG pairs within 2.5 Å in frame 0, whatever the residue is named | 6 bonds, 1.93–2.07 Å |
| **Ligand binding site** | Residues with any atom within 4.5 Å of the ligand in frame 0 | 19, e.g. ASP171, SER195 |
| **pKa & Protonation State** | PROPKA 3 pKa at frame 0 and the last frame; charged or neutral at your reference pH | 39 groups, none change state |

*Uses:* MDTraj `compute_rg`, `compute_dssp`, `compute_phi`, `compute_neighbors` (binding site), `compute_distances` (disulfides); SciPy `optimize.brentq` (pI); PROPKA `propka.run.single`.

*Why it matters.* Charge and pI predict solubility and behaviour in a buffer; GRAVY hints at membrane or
aggregation tendency; outliers flag strained or mis-modelled backbone; protonation states decide which
residues carry charge in the simulation.

*Pitfalls.* Sequence-based pI and charge ignore the 3D environment; PROPKA's per-residue values include
it. Glycines legitimately sit at φ > 0°, so a few outliers are normal. "Frame 0" means the first
trajectory frame when a DCD is loaded.

#### Ligand page · ? → `verdantmol_ligand.py`

Bond orders are perceived from the ligand's 3D frame-0 geometry with RDKit; the net charge is tried as
0, +1, −1, +2, −2 unless you set it under **Net charge override**.

- **2D structure** (↓ PNG), **SMILES** and **InChIKey** with copy buttons. Trypsin: `PXXJHWLDUBFPOL-UHFFFAOYSA-O`, charge +1.
- **Molecular framework and Bemis–Murcko scaffold**: the ring systems and linkers, the skeleton chemists compare compound series by.
- **Physicochemical properties**: MW 121.16, heavy atoms 9, LogP −0.85, TPSA 51.6, HBD 2, HBA 0, Fsp³ 0,
  rotatable bonds 1, aromatic rings 1, molar refractivity 36.66, **LogS (ESOL)** −0.48 (Delaney 2004),
  **QED** 0.369 (moderate drug-likeness), **SA score** 2.6 (easy to make; Ertl 2009).
- **Lipinski's Rule of Five**: 0 violations. **Drug-likeness filters**: Veber pass, Ghose fail (too
  small), PAINS pass, Brenk fail (imine alerts).
- **Ligand RMSD vs the PDB** (heavy atoms, backbone-aligned, not symmetry corrected): min 0.301,
  max 1.595, mean 0.923 Å.
- **Ligand pKa (pkasolver)**: **Run pKa** predicts a microstate pKa for each ionisable atom with
  pkasolver, a graph neural network trained on measured pKa values, and highlights the sites on the
  drawing (↓ CSV). Known limit: amidines such as benzamidine get no pKa, so trypsin's ligand shows none.

*Uses:* RDKit `rdDetermineBonds.DetermineBonds`, `Chem.MolToSmiles`, `Chem.MolToInchiKey`, `Crippen.MolLogP`/`MolMR`, `Descriptors.MolWt`, `Lipinski`, `rdMolDescriptors.CalcTPSA`, `QED.qed`, Contrib `sascorer`, `FilterCatalog` (PAINS, Brenk), `rdMolDraw2D`; MDTraj `superpose` for the RMSD; pkasolver `query.calculate_microstate_pka_values` for the pKa
(the script's `--pka` option).

*Pitfalls.* Wrong bond orders give wrong properties: if the drawing looks wrong, set the net charge.
Rules such as Ro5 describe typical oral drugs; they don't make a molecule good or bad.

### 5.3 Analysis: stability

| Tool · ? script | Measures | Main inputs | How to read it | Trypsin |
| --- | --- | --- | --- | --- |
| **RMSD** · `rmsd.py` | Distance of each frame's structure from a reference after superposition (Å) | reference (PDB, frame, last), selection, ligand, symmetry correction | A plateau means the structure has settled; steady climbing means it is still changing | backbone mean 0.756, max 1.025 Å |
| **RMSF** · `rmsf.py` | How much each residue fluctuates around its average position (Å) | selection | Peaks are flexible loops and termini; low values are the rigid core | 0.28–1.33 Å |
| **Radius of Gyration** · `rg.py` | Compactness (Å) | ligand | Flat = stable fold; rising = unfolding or opening | ≈ 16.3 Å |
| **SASA** · `sasa.py` | Solvent-accessible surface per residue or of the ligand (Å², Shrake–Rupley) | residue IDs, include ligand, buried surface | Falling ligand SASA means it is buried in the pocket | SER195 ≈ 52.7 Å² |
| **COM Distance** · `com.py` | Distance between the centres of two groups (Å) | two groups | A growing protein–ligand distance can mean unbinding | mean 11.13 Å |

*Uses:*
- **RMSD**: `mdtraj.load`, `Trajectory.superpose` (Kabsch fit), `Topology.select`; NumPy `linalg.svd` for the refit; RDKit `rdDetermineBonds.DetermineBonds`, `Chem.CanonicalRankAtoms`, `Mol.GetSubstructMatches` for symmetry.
- **RMSF**: `mdtraj.load`, `Trajectory.superpose`; NumPy mean and sqrt.
- **Radius of Gyration**: `mdtraj.compute_rg` and mass-weighted NumPy sums.
- **SASA**: `mdtraj.shrake_rupley` (mode `residue`).
- **COM Distance**: `mdtraj.load`, `Topology.select`; NumPy mean and `linalg.norm`.

*Pitfalls.* RMSD depends on what you align on and what you measure, so always report both. A symmetric
ligand can look as if it moved when it only flipped: tick **symmetry correction** (RDKit finds the
equivalent atom orderings and the smallest RMSD is kept). With it on you get an overlay of corrected and
uncorrected ligand RMSD, separate charts for each, and a chart of **which mapping won each frame**
(0 = identity), with a per-frame CSV. On trypsin the identity wins every frame: the lower corrected curve
comes from refitting the ligand onto itself, not from atoms swapping.

### 5.4 Analysis: structure

- **Clustering** · `cluster.py`: groups similar frames. Frames are aligned on Cα, projected onto their two
  main principal components (PCA), then grouped by **k-means** or **Ward hierarchical** clustering. Each
  cluster has a population and a *representative* frame (nearest its centre) that you can export as PDB
  or DCD. Trypsin: PC1 15.8 %, PC2 6.3 % of the variance. *Pitfall:* k-means labels are arbitrary, so
  compare populations, not cluster numbers. *Uses:* `Trajectory.superpose`; NumPy `linalg.svd` (PCA); SciPy `cluster.vq.kmeans2` or `cluster.hierarchy.linkage` (Ward) + `fcluster`.
  - **Compare clusters**: choose a metric (backbone or ligand RMSD, ligand or residue-set SASA,
    macromolecule or ligand Rg, COM distance, **RMSD to Center** = each frame's Cα RMSD to its own
    cluster's representative) and see its distribution in each cluster.
- **DSSP** · `dssp.py`: secondary structure (helix, strand, coil) per residue per frame, as a heatmap.
  Trypsin is a β-rich protease: H 9.9 %, E 33.8 %, C 56.3 %. *Uses:* `mdtraj.compute_dssp` (simplified).
- **Phi/Psi** · `phipsi.py` and **Chi Analysis** · `chi.py`: backbone (φ, ψ) and side-chain (χ1–χ5)
  dihedral distributions for chosen residues, as histograms with a circular KDE. A side-chain rotamer
  flip shows up as a new peak. *Uses:* `mdtraj.compute_phi`, `compute_psi`; NumPy `histogram` and a wrapped-Gaussian KDE (Phi/Psi); `mdtraj.compute_chi1` … `compute_chi5`; NumPy `histogram` and KDE (Chi).
- **Watson-Crick (RNA/DNA)** · `wc.py`: for each base pair, hydrogen-bond distances, C1′–C1′ distance,
  angle between base planes, and **major and minor groove widths** (P–P distances 3–4 pairs apart minus
  5.8 Å; El Hassan & Calladine). Try `examples/dna/1BNA.pdb`: major ≈ 11–12.7 Å, minor down to ≈ 3.1 Å.
  Greyed out for protein-only systems. *Uses:* `mdtraj.load`, `Topology.select`; NumPy `linalg.svd` (base-plane normals), `linalg.norm`, `arccos`.
- **Dihedral** · `dihedral.py` and **Angle** · `angle.py`: any 4-atom dihedral or 3-atom angle over time.
  Pick atoms by clicking the **2D ligand drawing** (atoms labelled with their PDB names), with the atom
  chips, or with **Manual Selection** (one MDTraj selection per atom). Dihedral atoms must be bonded in
  the order 1–2–3–4. Degrees or radians. *Uses:* `mdtraj.compute_dihedrals` (Dihedral), `mdtraj.compute_angles` (Angle); RDKit drawing for the atom picker.

### 5.5 Analysis: interactions

- **Contact Map** · `contacts.py`: how often each residue pair, or residue–ligand pair, is in contact over
  the trajectory. *Uses:* `mdtraj.compute_neighborlist`; NumPy counting.
- **Native Contacts** · `native.py`: the fraction **Q(t)** of the reference frame's Cα contacts (within
  8 Å, |i − j| ≥ 3) still formed at each frame. Q near 1 = the native fold is kept. Trypsin: 703 contacts,
  Q mean 0.93. *Uses:* `mdtraj.compute_distances`; NumPy `triu_indices`.
- **Interaction Map (ProLIF)** · `prolif.py`: ProLIF's interaction fingerprint between ligand and protein
  for every frame (H-bond donor or acceptor, ionic, cation–π, π-stacking, hydrophobic, van der Waals…).
  Interactions present in at least the **frequency threshold** of frames are drawn as an interactive
  ligand network (HTML) or a per-frame barcode (PNG), plus a CSV table. Trypsin: benzamidine's amidinium
  binds **ASP171** (ionic 100 %, H-bond 94 %) and **CYX197**, the classic trypsin S1-pocket contacts.
  About a minute at stride 1. *Uses:* MDAnalysis `Universe`, `AtomGroup.guess_bonds`, `transformations.unwrap`; ProLIF `Fingerprint.run`, `to_dataframe`, `Molecule.from_mda`, `LigNetwork.from_fingerprint`, `plot_barcode`.
- **Ion–Water RDF** · `rdf.py`: radial distribution function g(r) of water oxygens around ions, and the
  coordination number. Trypsin's Cl⁻: first peak 3.23 Å, coordination ≈ 7.1. *Uses:* `mdtraj.compute_distances` (minimum image); NumPy `histogram`, `cumsum`.

### 5.6 Analysis: other

- **Ramachandran Plot** · `rama.py`: φ/ψ of every residue against the allowed regions. *Uses:* `mdtraj.compute_phi`, `compute_psi`.
- **pKa Trajectory** · `pkatraj.py`: PROPKA pKa of each titratable residue (ASP, GLU, HIS, LYS, CYS, TYR)
  in every (strided) frame, as a heatmap centred on your pH (red = acidic, blue = basic). Trypsin:
  37 residues × 225 frames (all 12 cysteines are in disulfides, so they don't titrate). Look for residues
  whose pKa crosses the pH: their protonation state may be wrong in a fixed-charge simulation. *Uses:* PROPKA `propka.run.single` on each frame (written with MDTraj `Trajectory.save`).
- **Valence Check** · `valence.py`: atoms with more bonds than their element allows (a five-bonded
  carbon, an over-protonated nitrogen): a quick sanity check of a prepared structure. Trypsin: no errors. *Uses:* RDKit `Chem.MolFromPDBBlock` (proximity bonding), `Bond.GetBondTypeAsDouble`.

### 5.7 Viewer

A 3D view of the loaded system: the protein as a rainbow cartoon (N- to C-terminus), the ligand as green
sticks, and ions as small spheres. Water is hidden. Every frame is superposed on the first by its backbone,
so you see internal motion rather than tumbling.

- **Playback**: ▶/❚❚, ⏮ ⏭, and a frame slider. Keys: → next frame, ← previous, Space play/pause.
- **Representations**: Cartoon, Stick, Sphere, Line or Surface for the macromolecule.
- **Inspect**: hover an atom for its residue and name; click it for residue, chain, atom, element, serial
  and B-factor.
- **📷 Save PNG**: the current view, named from the PDB and the frame number.
- **Objects**: type a selection and press **Add** to make a named object with its own representation
  (stick, sphere, line, cartoon, surface) and colour; tick it to show or hide it. Two selection languages:
  **MDTraj** (`resname LIG`, `protein and resid 188 to 195`; it has no distance-based `around`) and
  **PyMOL>** (`byres (resn LIG around 4.5) and polymer`, `chain A and resi 189-195`). On trypsin the PyMOL
  example selects 234 atoms of the binding pocket.
- **Sequence strip**: the one-letter sequence under the view; click a residue to add it as an object.
- **📏 Measure**: click two atoms for a distance (Å) or three for an angle (°); a fourth click starts again.
  Measurements follow the atoms as frames play.
- **Align structure (PyMOL)**: give the path of another PDB and pick a method: `align` (pairs residues by
  sequence, then fits), `super` (structure only, for unrelated sequences) or `cealign` (Combinatorial
  Extension, for distant homologues). The moved structure appears as a violet cartoon with its RMSD and atom
  count (↓ PDB). Aligning trypsin's own crystal PDB onto frame 0 gives 0.708 Å over 2,503 atoms: the
  equilibrated structure has moved a little from the crystal. PyMOL's `align`/`super` reject outliers in
  cycles, so their RMSD covers the atoms they kept, not every atom. "?" script: `align.py`.
- **Volumetric density**: where water oxygens (or the ligand) sit over the run. Each 1 Å voxel around the
  protein gets the fraction of frames that hold an atom of the group; the map is smoothed with a 1 Å Gaussian
  and scaled so its peak is 1, then drawn as a cyan isosurface. Low isovalues (≈0.3) show bulk water hugging
  the protein; high ones (0.7+) keep only ordered water sites. ↓ .cube opens in PyMOL or VMD. On trypsin
  the raw peak occupancy is 0.78 for water and 0.87 for the ligand (every 5th frame). "?" script:
  `volmap.py`.

*Uses:* MDTraj `load`, `Trajectory.superpose`, `atom_slice`, `save_pdb`, `Topology.select` on the server
(one frame per request); PyMOL `cmd.read_pdbstr`, `cmd.iterate` (PyMOL selections), `cmd.align`/`super`/
`cealign`, `cmd.get_pdbstr`; NumPy and SciPy `ndimage.gaussian_filter` for the density; 3Dmol.js
`createViewer`, `addModel`, `setStyle`, `addStyle`, `addSurface`, `addCylinder`, `addVolumetricData`,
`setClickable`, `setHoverable`, `pngURI` in the browser.

### 5.8 MD Setup

Build an OpenMM system from a PDB, test it, run it and download the results. Outputs land in
`~/VerdantMol_outputs`. Needs the MD engine (its conda environment).

### 5.9 File Converter

- **MDConvert**: convert a trajectory between DCD, XTC, TRR, GRO, NetCDF, MDCRD, HDF5, PDB, LAMMPS dump
  and XYZ (via MDTraj), with stride, start and stop frame, and an optional atom selection.
- **CatDCD**: join, slice and strip DCD files.

---

## 6. Outputs and files

- Downloads (CSV, PNG, HTML, scripts) go to your browser's download folder.
- Files the server writes (converted trajectories, exported cluster frames, MD runs) go to
  `~/VerdantMol_outputs` (or `VERDANTMOL_OUTPUTS`).

---

## 7. Troubleshooting

| Symptom | Fix |
| --- | --- |
| `VerdantMol needs 'uv'` or `'npm'` | Install it (section 2.2) and run `./start.sh` again. |
| "conda not found: MD Setup will be unavailable" | Install Miniforge, or set `ENGINE_PYTHON` to an existing OpenMM environment. |
| `Address already in use` | Another program has the port: `WEB_PORT=… API_PORT=… ENGINE_PORT=… ./start.sh`. |
| "No session loaded" after reloading the page | The loaded files are kept in the page; load them again. |
| A tool is greyed out | The system lacks what it needs (a ligand, protein or nucleic acid). |
| The ligand drawing or properties look wrong | Bond orders depend on the net charge: set it under **Net charge override**. |
| Interaction Map reports a "fragmented residue" | Residues must be whole in the PDB. VerdantMol guesses bonds on the PDB and unwraps the trajectory, so check the PDB itself. |
| A **?** button is missing after an update | Reload the page; the list of scripts is read once per page load. |
| A downloaded script fails with `ImportError` | Install the packages named in its header, and keep its downloaded name. |
| Ligand pKa says pkasolver is not installed | Run `cd server && sh scripts/fetch_pkasolver.sh && uv sync --extra pka`, then restart. |
| Analyses are slow | Raise **Stride** in the sidebar. ProLIF and pKa Trajectory are the slowest. |

---

## 8. For developers

```bash
cd server && uv run pytest && uv run ruff check . && uv run ruff format --check .
cd web && npx tsc -b && npx biome check src
```

- Science lives in `server/verdantmol_api/science/`, HTTP endpoints in `server/verdantmol_api/endpoints/`;
  long jobs run through `/api/tasks/{tool}`.
- How-scripts live in `server/verdantmol_api/how_scripts/<tool>.py`. A new script is picked up by the
  **?** button automatically; add a test that it matches the app (see `tests/test_how_scripts.py`).
  Comments stay short (at most three lines per block), which a test enforces.
- Web tools live in `web/src/screens/simulation/tools/`; the tool catalog is in `AnalysisScreen.tsx`.

---

## 9. Glossary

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
| **Groove width** | Width of the major and minor grooves of a DNA or RNA double helix. |

---

## 10. Credits and licences

Bundled data and third-party files:

- `examples/dna/1BNA.pdb`: the Dickerson B-DNA dodecamer from the RCSB Protein Data Bank.
- `examples/trypsin/`: the trypsin–benzamidine sample system used throughout this README, from
  *Molecular dynamics dataset of Trypsin-Benzamidine* by Nuria Plattner, Ignasi Buch, Toni Giorgino,
  Gianni De Fabritiis and Frank Noé (Zenodo, 2023), DOI
  [10.5281/zenodo.8249902](https://doi.org/10.5281/zenodo.8249902), licensed under
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). If you use the data, cite the dataset and its
  two papers: Plattner & Noé, *Nat. Commun.* 6, 7653 (2015),
  [doi:10.1038/ncomms8653](https://doi.org/10.1038/ncomms8653); and Buch, Giorgino & De Fabritiis,
  *PNAS* 108, 10184–10189 (2011), [doi:10.1073/pnas.1103547108](https://doi.org/10.1073/pnas.1103547108).
- `server/verdantmol_api/bin/catdcd-4.0b/`: CatDCD binaries from VMD (Theoretical and Computational
  Biophysics Group, UIUC).
- `web/public/logo.svg`: the VerdantMol logo.

It stands on open-source scientific software. Please cite the packages you use in published work, and see
each project's own licence:

- **MDTraj** (trajectory analysis, DSSP, SASA) and **MDAnalysis** (used by ProLIF)
- **RDKit** (chemistry, drawings, descriptors, QED, SA score, filters)
- **ProLIF** (interaction fingerprints), **PROPKA 3** (protein pKa) and **pkasolver** (ligand pKa; MIT)
- **PyMOL** open-source (Viewer selections and alignment), installed as `pymol-open-source-whl`
- **NumPy** and **SciPy** (PCA, clustering, statistics); **OpenMM** and **AmberTools** (MD Setup)
- **3Dmol.js** (the 3D viewer; BSD)
- **FastAPI**, **React**, **Vite** and **Tailwind CSS** (the app itself)

Methods follow the literature: Kabsch (superposition), Shrake & Rupley (SASA), Kabsch & Sander (DSSP),
Kyte & Doolittle (GRAVY), Delaney (ESOL), Bickerton et al. (QED), Ertl & Schuffenhauer (SA score),
Lipinski, Veber and Ghose (drug-likeness rules), Baell & Holloway (PAINS), Brenk et al. (structural
alerts), El Hassan & Calladine (groove widths), Best, Hummer & Eaton (native contacts).

VerdantMol itself has no licence yet; until one is added, all rights are reserved by its author.
