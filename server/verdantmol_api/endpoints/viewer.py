"""Viewer: one trajectory frame at a time as PDB text, for the 3D view."""

from __future__ import annotations

import os
import tempfile
from functools import lru_cache

import mdtraj as md
import numpy as np
from fastapi import APIRouter
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from scipy.ndimage import gaussian_filter

from verdantmol_api.endpoints.stability import guarded
from verdantmol_api.science.stability import image_near_macro

router = APIRouter(prefix="/api/viewer", tags=["viewer"])
SOLVENT = "water or resname NA CL K SOD CLA POT"


@lru_cache(maxsize=4)
def _trajectory(pdb_path: str, dcd_path: str | None, with_solvent: bool) -> md.Trajectory:
    """Load, unwrap and superpose a run once; recent runs stay cached.

    Solvent and ions are dropped unless with_solvent is set.
    """
    ref = md.load(pdb_path)
    traj = image_near_macro(md.load(dcd_path, top=ref)) if dcd_path else ref
    if not with_solvent:
        traj = traj.atom_slice(ref.topology.select(f"not ({SOLVENT})"))
    # Keep the view steady: superpose every frame on the first by its backbone (or all atoms).
    fit = traj.topology.select("backbone")
    return traj.superpose(traj, 0, atom_indices=fit if fit.size else None)


class FrameBody(BaseModel):
    """One frame to show (clamped to the run), with or without solvent."""

    pdb_path: str
    dcd_path: str | None = None
    frame: int = 0
    solvent: bool = False


@router.post("/frame", response_class=PlainTextResponse)
def frame(body: FrameBody) -> str:
    """One frame as PDB text, for the 3D viewer."""

    def build() -> str:
        """Write the frame to a temporary PDB file and return its text."""
        traj = _trajectory(body.pdb_path, body.dcd_path, body.solvent)
        i = max(0, min(body.frame, traj.n_frames - 1))
        fd, path = tempfile.mkstemp(suffix=".pdb")
        os.close(fd)
        try:
            traj[i].save_pdb(path)
            with open(path) as fh:
                return fh.read()
        finally:
            os.unlink(path)

    return guarded(build)


def _frame0_pdb(pdb_path: str, dcd_path: str | None) -> str:
    """First frame as PDB text, as the viewer shows it."""
    return frame(FrameBody(pdb_path=pdb_path, dcd_path=dcd_path, frame=0))


def _pymol():
    """PyMOL's command API, reset to an empty session."""
    try:
        from pymol import cmd
    except ImportError as e:
        raise ValueError(
            "PyMOL is not installed: run `uv sync --extra pymol` in server/, then restart."
        ) from e
    cmd.reinitialize()
    return cmd


class SelectBody(BaseModel):
    """A selection to resolve, in MDTraj's language or PyMOL's."""

    pdb_path: str
    dcd_path: str | None = None
    selection: str
    engine: str = "builtin"  # builtin (MDTraj language) | pymol


@router.post("/select")
def select(body: SelectBody) -> dict:
    """Atom serials (as in the frame PDB) matching a selection."""

    def run() -> dict:
        """Resolve the selection with the chosen engine."""
        if body.engine == "pymol":
            cmd = _pymol()
            cmd.read_pdbstr(_frame0_pdb(body.pdb_path, body.dcd_path), "sys")
            serials: list[int] = []
            try:
                cmd.iterate(
                    f"sys and ({body.selection})", "serials.append(int(ID))", space={"serials": serials}
                )
            except Exception as e:  # PyMOL raises its own error type for bad syntax
                raise ValueError(f"PyMOL could not read '{body.selection}' ({e}).") from e
            return {"serials": serials}
        top = _trajectory(body.pdb_path, body.dcd_path, False).topology
        try:
            idx = top.select(body.selection)
        except Exception as e:  # MDTraj raises several types for bad syntax
            raise ValueError(f"Selection not understood: '{body.selection}' ({e}).") from e
        # Serials as written in the frame PDB (they skip a number at each TER record).
        pdb = _frame0_pdb(body.pdb_path, body.dcd_path)
        serials = [int(line[6:11]) for line in pdb.splitlines() if line.startswith(("ATOM", "HETATM"))]
        return {"serials": [serials[i] for i in idx]}

    return guarded(run)


class AlignBody(BaseModel):
    """Second structure to superpose, and the PyMOL method to use."""

    pdb_path: str
    dcd_path: str | None = None
    target_path: str
    method: str = "align"  # align (sequence) | super (structure only) | cealign


@router.post("/align")
def align(body: AlignBody) -> dict:
    """Superpose a second structure onto the loaded system's frame 0 with PyMOL."""

    def run() -> dict:
        """Superpose with PyMOL and return the RMSD, atom count and moved PDB."""
        if body.method not in ("align", "super", "cealign"):
            raise ValueError("method must be align, super or cealign.")
        cmd = _pymol()
        cmd.read_pdbstr(_frame0_pdb(body.pdb_path, body.dcd_path), "ref")
        cmd.load(body.target_path, "target")
        cmd.remove("target and (solvent or inorganic)")
        if body.method == "cealign":
            r = cmd.cealign("ref and polymer and name CA", "target and polymer and name CA")
            rmsd, n = float(r["RMSD"]), int(r["alignment_length"])
        else:
            fn = cmd.align if body.method == "align" else cmd.super
            r = fn("target and polymer", "ref and polymer")
            rmsd, n = float(r[0]), int(r[1])
        return {"rmsd": round(rmsd, 3), "n_atoms": n, "pdb": cmd.get_pdbstr("target")}

    return guarded(run)


class VolBody(BaseModel):
    """Density map options: which group, voxel size in Å, and frame stride."""

    pdb_path: str
    dcd_path: str | None = None
    target: str = "water"  # water | ligand | custom
    selection: str = ""
    ligand: str = "LIG"
    voxel: float = 1.0
    stride: int = 1


@router.post("/volmap")
def volmap(body: VolBody) -> dict:
    """Occupancy density of a group over the trajectory, as a Gaussian cube file: the fraction
    of frames in which each voxel holds an atom of the group, smoothed and scaled to peak 1."""

    def run() -> dict:
        """Count per-voxel occupancy over frames, smooth it and write a cube file."""
        traj = _trajectory(body.pdb_path, body.dcd_path, True)[:: max(1, body.stride)]
        top = traj.topology
        sel = {"water": "water and element O", "ligand": f"resname {body.ligand}"}.get(
            body.target, body.selection
        )
        idx = top.select(sel)
        if idx.size == 0:
            raise ValueError(f"'{sel}' matches no atoms.")
        xyz = traj.xyz[:, idx] * 10  # Å

        # Box around the solute (where the eye is), padded by 5 Å.
        solute = top.select(f"not ({SOLVENT})")
        # MDTraj works in nm; the grid is laid out in Å.
        lo = traj.xyz[0, solute].min(0) * 10 - 5
        hi = traj.xyz[0, solute].max(0) * 10 + 5
        v = max(0.25, body.voxel)
        shape = np.ceil((hi - lo) / v).astype(int)
        grid = np.zeros(shape)
        # Count each voxel at most once per frame, so values become the fraction of frames occupied.
        for f in range(traj.n_frames):
            cell = np.floor((xyz[f] - lo) / v).astype(int)
            ok = np.all((cell >= 0) & (cell < shape), axis=1)
            occupied = np.unique(cell[ok], axis=0)
            grid[tuple(occupied.T)] += 1

        grid /= traj.n_frames
        peak_occupancy = float(grid.max())
        # Each atom fills one voxel, so smooth with a 1 Å Gaussian and scale the peak to 1.
        grid = gaussian_filter(grid, sigma=1.0 / v)
        grid /= grid.max() or 1.0

        bohr = 1 / 0.529177  # cube files use bohr
        # Gaussian cube layout: two comment lines, origin, three axis lines, one dummy atom, then
        # the values six per line.
        lines = ["VerdantMol volmap", f"{sel}", f"1 {lo[0] * bohr:.4f} {lo[1] * bohr:.4f} {lo[2] * bohr:.4f}"]
        for k in range(3):
            step = [0.0, 0.0, 0.0]
            step[k] = v * bohr
            lines.append(f"{shape[k]} {step[0]:.5f} {step[1]:.5f} {step[2]:.5f}")
        lines.append(f"1 0.0 {lo[0] * bohr:.4f} {lo[1] * bohr:.4f} {lo[2] * bohr:.4f}")
        flat = grid.reshape(-1)
        lines += [" ".join(f"{x:.4f}" for x in flat[i : i + 6]) for i in range(0, flat.size, 6)]
        return {
            "cube": "\n".join(lines) + "\n",
            "max": 1.0,
            "peak_occupancy": round(peak_occupancy, 3),
            "n_frames": traj.n_frames,
            "selection": sel,
        }

    return guarded(run)
