"""HTTP wrapper around MD Setup (src/md_setup).

VerdantMol's API calls this server to build, test and run OpenMM
simulation folders, so the heavy conda stack (OpenMM,
openmmforcefields, AmberTools, OpenFF) lives in its own environment
(md-engine/.conda-env) instead of the API's.

start.sh launches it with:

    .conda-env/bin/uvicorn server:app --host 127.0.0.1 --port 8193
"""

import os
import sys
from pathlib import Path

# Put this interpreter's own environment first on PATH (and set
# AMBERHOME) so AmberTools binaries resolve without the env being
# activated.
_ENV_PREFIX = Path(sys.executable).resolve().parent.parent
os.environ["PATH"] = f"{_ENV_PREFIX / 'bin'}{os.pathsep}{os.environ.get('PATH', '')}"
os.environ.setdefault("AMBERHOME", str(_ENV_PREFIX))

from fastapi import FastAPI, HTTPException  # noqa: E402
from pydantic import BaseModel  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent / "src"))

app = FastAPI(title="VerdantMol MD engine")


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness/readiness probe target."""
    return {"status": "ok"}


# ── MD Setup (OpenMM) ────────────────────────────────────────────────────
# Builds a self-contained OpenMM run folder (see src/md_setup), dry-runs it,
# and runs it in the background as a detached `python run_md.py` process.

import json as _json  # noqa: E402
import signal as _signal  # noqa: E402
import subprocess as _subprocess  # noqa: E402

from md_setup.build import BuildError, build as _md_build, dry_run as _md_dry_run  # noqa: E402


class MdBuildRequest(BaseModel):
    """POST /md/build: receptor PDB, optional ligand SDF, run folder, settings."""

    receptor_pdb: str
    ligand_sdf: str | None = None
    out_dir: str
    options: dict = {}


class MdFolderRequest(BaseModel):
    """A run folder, with optional dry-run length or platform."""

    out_dir: str
    steps: int = 1000
    platform: str | None = None


def _md_folder(path: str) -> Path:
    """The run folder, if it holds an md_config.json; 400 otherwise."""
    p = Path(path)
    if not (p / "md_config.json").exists():
        raise HTTPException(400, f"Not an MD run folder: {p}")
    return p


@app.post("/md/build")
def md_build(req: MdBuildRequest) -> dict:
    """Parameterise and solvate the system and write the run folder."""
    for f in (req.receptor_pdb, req.ligand_sdf):
        if f and not Path(f).exists():
            raise HTTPException(400, f"File not found: {f}")
    try:
        return _md_build(req.receptor_pdb, req.ligand_sdf, req.out_dir, req.options)
    except BuildError as e:
        raise HTTPException(400, str(e)) from e
    except Exception as e:  # noqa: BLE001
        raise HTTPException(500, f"{type(e).__name__}: {e}") from e


@app.post("/md/test")
def md_test(req: MdFolderRequest) -> dict:
    """Minimise briefly and time a few MD steps on this machine."""
    folder = _md_folder(req.out_dir)
    try:
        return _md_dry_run(str(folder), steps=max(100, min(req.steps, 20000)))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(500, f"Dry run failed: {type(e).__name__}: {e}") from e


def _pid_alive(folder: Path) -> int | None:
    """PID of the folder's simulation if it is still running, else None."""
    pid_file = folder / "run.pid"
    if not pid_file.exists():
        return None
    pid = int(pid_file.read_text().strip() or 0)
    try:
        os.kill(pid, 0)
    except OSError:
        return None
    # A finished child stays a zombie until reaped; reap without blocking.
    try:
        done, _ = os.waitpid(pid, os.WNOHANG)
        if done == pid:
            return None
    except ChildProcessError:
        pass
    return pid


@app.post("/md/run")
def md_run(req: MdFolderRequest) -> dict:
    """Start run_md.py in the background (continues from a checkpoint)."""
    folder = _md_folder(req.out_dir)
    if _pid_alive(folder):
        raise HTTPException(409, "This simulation is already running.")
    cmd = [sys.executable, "run_md.py"] + (["--platform", req.platform] if req.platform else [])
    log = open(folder / "run.log", "a")  # noqa: SIM115 (owned by the child)
    proc = _subprocess.Popen(cmd, cwd=folder, stdout=log, stderr=_subprocess.STDOUT, start_new_session=True)
    (folder / "run.pid").write_text(str(proc.pid))
    return {"pid": proc.pid}


@app.post("/md/stop")
def md_stop(req: MdFolderRequest) -> dict:
    """Stop a running simulation; re-running continues from the checkpoint."""
    folder = _md_folder(req.out_dir)
    pid = _pid_alive(folder)
    if pid:
        os.killpg(pid, _signal.SIGTERM)
    return {"stopped": bool(pid)}


@app.post("/md/status")
def md_status(req: MdFolderRequest) -> dict:
    """Stages done, the running stage's latest log line, and the run log tail."""
    folder = _md_folder(req.out_dir)
    cfg = _json.loads((folder / "md_config.json").read_text())
    done_file = folder / "stage_done.txt"
    done = done_file.read_text().split() if done_file.exists() else []
    latest = {}
    for stage in ("production", "equilibrate", "heat"):
        log = folder / f"{stage}.log"
        if log.exists():
            lines = [ln for ln in log.read_text().splitlines() if ln and not ln.startswith("#")]
            header = log.read_text().splitlines()[0].lstrip('#"').replace('"', "").split(",")
            if lines:
                latest = {"stage": stage, **dict(zip(header, lines[-1].split(","), strict=False))}
            break
    run_log = folder / "run.log"
    return {
        "running": bool(_pid_alive(folder)),
        "stages_done": done,
        "latest": latest,
        "log_tail": run_log.read_text().splitlines()[-15:] if run_log.exists() else [],
        "has_trajectory": (folder / "production.dcd").exists(),
        "production_ns": cfg["production_ns"],
    }
