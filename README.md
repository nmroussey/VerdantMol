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

## Quick start

On macOS (tested) or Linux, with [uv](https://docs.astral.sh/uv/), [Node.js](https://nodejs.org/) 22.12 or
newer and, for MD Setup only, [conda](https://docs.conda.io/) (Miniforge works well):

```bash
git clone <this repository> verdant_mol
cd verdant_mol
./start.sh
```

Then open **http://localhost:5273**. To try it, go to **Simulation Analysis**, press **Try the bundled trypsin
example**, set **Ligand residue name** to `BEN` under **Reading options**, and press **Open →**.
Press **Ctrl-C** in the terminal to stop.

On Linux, follow [linux/README.md](linux/README.md) for the system packages to install first.

The first run installs everything from lock files (a few minutes, plus several more for the MD engine's
conda environment). Later runs start in seconds. Without conda, everything except MD Setup still works.

## How it runs

`start.sh` starts three small local services:

| Part | Folder | Port | What it does |
| --- | --- | --- | --- |
| Web app | `web/` | 5273 | The interface (React, Vite, Tailwind) |
| Analysis API | `server/` | 8100 | Analyses and file handling (FastAPI with MDTraj, RDKit, ProLIF, PROPKA) |
| MD engine | `md-engine/` | 8193 | OpenMM, openmmforcefields and AmberTools for MD Setup |

All three listen on `127.0.0.1` only, so nothing is reachable from other machines. Change the ports with
`WEB_PORT`, `API_PORT` and `ENGINE_PORT`, for example `WEB_PORT=5300 ./start.sh`.

## What's inside

| Module | What it does |
| --- | --- |
| **Simulation Analysis** | Motion, Shape, Torsions, Contacts and Chemistry analyses, System molecule information, a 3D viewer, a PDF summary and the "How can I help?" assistant |
| **MD Setup** | Builds, tests and runs OpenMM simulations of proteins and ligands |
| **File Converter** | Converts, joins and slices trajectories (MDConvert, CatDCD) |

**Files it reads.** Structures: PDB, PSF, PRMTOP/PARM7, GRO, MOL2 and mmCIF. Trajectories: DCD, XTC, TRR,
NetCDF, HDF5, MDCRD, LAMMPS dump and XYZ. You pick files from your own disk; nothing is uploaded.

**Files it writes.** Charts download as CSV and PNG to your browser's download folder. Converted
trajectories, cluster frames and MD runs go to `~/VerdantMol_outputs` (change it with
`VERDANTMOL_OUTPUTS`).

## Learn from the "?" scripts

Every analysis tool has a **?** button that downloads a standalone, commented Python script
(`verdantmol_<tool>.py`) doing the same calculation. The test suite checks that each script gives the same
numbers as the app on the trypsin example.

```bash
python verdantmol_rmsd.py --help
python verdantmol_rmsd.py --topology nowat_noCa.pdb --trajectory I9R6-NATHAN_bennop-RND5870_4.filtered.dcd --csv rmsd.csv
```

Change a cutoff, print an intermediate array or run it on your own system to see how the method works.

## Full guide

The **[full guide](server/README.md)** has:

- installation in detail and the exact pinned version of every package;
- a first session with the bundled trypsin–benzamidine example;
- each tool: what it measures, how to read it, and its pitfalls;
- troubleshooting, known limitations, notes for developers and a glossary.

VerdantMol is a beta, tested on macOS (Apple silicon) and Ubuntu 24.04 (ARM64). The Ubuntu tests and the Linux
install commands were worked out entirely by Claude, using Docker only as a clean test machine. Please report
anything that goes wrong.

## Licence

GNU General Public License v3.0; see [LICENSE](LICENSE). Bundled data and the open-source packages
VerdantMol builds on are credited in the [full guide](server/README.md#11-credits-and-licences).
