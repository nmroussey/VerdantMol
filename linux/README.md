# Installing VerdantMol on Linux

These steps install VerdantMol directly on Linux (no Docker, no virtual machine) and start it with the same
`start.sh` as on macOS. They were written for **Ubuntu 24.04** and checked step by step on a clean copy of
it (see [What was tested](#what-was-tested)). Other distributions should work with their own names for the
system packages in step 1.

You need about **20 GB** of free disk (most of it PyTorch, used for ligand pKa, and the MD engine's conda
environment) and at least **8 GB** of memory: creating the MD engine's environment can run out of memory
with less.

## 1. System packages

```bash
sudo apt-get update
sudo apt-get install -y git curl ca-certificates python3 lsof procps libatomic1 libgl1 libglib2.0-0 libxrender1 libxext6
```

| Package | Why |
| --- | --- |
| `git` | Downloads pkasolver (ligand pKa) on the first run |
| `curl`, `ca-certificates` | Download the installers below |
| `python3` | Patches pkasolver after download (the app itself uses its own Python 3.12) |
| `lsof`, `procps` | Let `start.sh` find and stop a VerdantMol left running on its ports |
| `libatomic1` | Needed by recent Node.js builds |
| `libgl1`, `libglib2.0-0`, `libxrender1`, `libxext6` | Libraries PyMOL loads (Viewer selections and alignment) |

## 2. uv (Python packages for the analysis API)

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

uv downloads the exact Python version the API needs (3.12.7) by itself.

## 3. Node.js (the web app)

The web app needs Node.js 22.12 or newer; the tested version is in `web/.nvmrc`. The Node.js in Ubuntu's own
packages is too old, so install it with [nvm](https://github.com/nvm-sh/nvm):

```bash
curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.3/install.sh | bash
```

## 4. Miniforge (conda, for MD Setup only)

Skip this step if you do not need MD Setup: everything else works without conda.

```bash
curl -L -o /tmp/miniforge.sh "https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-Linux-$(uname -m).sh"
bash /tmp/miniforge.sh -b -p "$HOME/miniforge3"
"$HOME/miniforge3/bin/conda" init bash
```

**Now close the terminal and open a new one**, so uv, nvm and conda are on your `PATH`.

## 5. Get VerdantMol and install Node.js

```bash
git clone <this repository> verdant_mol
cd verdant_mol/web
nvm install          # reads web/.nvmrc and installs that Node.js version
cd ..
```

## 6. Start

```bash
./start.sh
```

The first run installs everything from the lock files: the API's Python packages, pkasolver, the web
packages and the MD engine's conda environment (from the exact versions in `md-engine/environment.yml`).
It takes 10 to 30 minutes, depending on your connection. Later runs start in a few seconds.

When the terminal shows `Local: http://localhost:5273/`, open **http://localhost:5273** in your browser.
Press **Ctrl-C** in the terminal to stop.

Ports, the outputs folder and the other options are the same as on macOS; see
[Options](../server/README.md#24-options) in the full guide. Outputs go to `~/VerdantMol_outputs`.

## Differences from macOS

- **ARM64 (aarch64) computers have no PyMOL.** The pinned PyMOL package exists for Linux x86-64 only, so on
  ARM64 `start.sh` says so and installs without it. The Viewer then uses its built-in selection language;
  choosing PyMOL says it is not installed. Everything else works.
- **MD engine versions.** On Apple silicon the MD engine is installed from an exact lock of every package.
  On Linux conda solves the environment from the exact versions in `md-engine/environment.yml` (OpenMM 8.6.1,
  AmberTools 26.0 and so on), so the top-level packages match but their dependencies may differ in build.
- **GPUs.** OpenMM uses the CPU unless it finds a working CUDA or OpenCL driver. GPU runs on Linux have not
  been tried.
- **CatDCD.** The bundled CatDCD binary runs on x86-64. On ARM64, use the built-in Python engine in the
  File Converter (DCD files only).
- **"Reveal"** for a master summary opens the folder with `xdg-open`, so it needs a desktop session.

## Troubleshooting

| Problem | What to do |
| --- | --- |
| `node: error while loading shared libraries: libatomic.so.1` | Install `libatomic1` (step 1). |
| `uv: command not found`, `nvm: command not found` or `conda: command not found` | Open a new terminal after steps 2 to 4, or run `source ~/.bashrc`. |
| `Killed` while creating the MD engine environment | Not enough memory. Close other programs and run `./start.sh` again; it starts over. |
| `VerdantMol cannot start: port 5273 … is used by another program` | Use another port: `WEB_PORT=5300 ./start.sh`, then open http://localhost:5300. |
| Ligand pKa says pkasolver is missing | `git` was not installed or offline on the first run. Install it, delete `server/.vendor` and run `./start.sh` again. |

More in [Troubleshooting](../server/README.md#7-troubleshooting) in the full guide.

## What was tested

These steps were run exactly as written, as a normal user, on a clean **Ubuntu 24.04** (in a container on a
Mac). Then the app was checked through its API: the start page loads, the trypsin example opens, RMSD,
ligand pKa (pkasolver) and a trajectory conversion work, and MD Setup builds a solvated protein and runs its
test simulation.

| Computer | Result |
| --- | --- |
| ARM64 (aarch64) | All of the above works except PyMOL: the pinned PyMOL package (`pymol-open-source-whl` 3.2.0.3) has no build for ARM64 Linux, so `start.sh` skips it. Only the Viewer's PyMOL selections and alignment are missing; the 3D viewer itself works. |
| x86-64 (emulated on the Mac) | Steps 1 to 5 work, and `start.sh` installs the API and web packages from the locks. The MD engine's conda environment ran out of memory while solving, and the API was too slow to start under emulation, so the running app could not be checked. PyMOL and the bundled CatDCD binary were checked separately and run. |

Not tested: the running app on x86-64 (see above), a real Linux desktop or laptop (with a browser, a GPU and a desktop session), other
distributions, MD Setup with a ligand, the master summary PDF, every analysis tool one by one, and the
optional local assistant.
