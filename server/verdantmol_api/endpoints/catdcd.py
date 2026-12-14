"""CatDCD-style DCD joining, slicing and stripping.

A built-in equivalent of VMD's catdcd utility (which has no conda or
PyPI distribution): concatenate several DCD files into one, keep a
frame window (first/last, 1-based and inclusive, like catdcd's
-first/-last), keep every Nth frame (-stride), and optionally keep an
atom subset (-i). Frames are streamed one at a time through mdtraj's
DCD reader/writer, so files larger than memory are fine and no
topology is needed unless atoms are chosen by selection.
"""

import platform
import shlex
import subprocess
import tempfile
from pathlib import Path

import mdtraj as md
import numpy as np
from fastapi import APIRouter, HTTPException
from mdtraj.formats import DCDTrajectoryFile
from pydantic import BaseModel

from verdantmol_api.config import OUTPUT_ROOT

router = APIRouter(prefix="/api")


class CatDcdInfoRequest(BaseModel):
    """Request body for POST /api/catdcd/info.

    Fields:
        inputs: Absolute DCD paths.
    """

    inputs: list[str]


class CatDcdRequest(BaseModel):
    """Request body for POST /api/catdcd/run.

    Fields:
        inputs: Absolute DCD paths, joined in this order.
        first: First frame to keep (1-based, counted over the joined
            frames), or None for the start.
        last: Last frame to keep (1-based, inclusive), or None for the end.
        stride: Keep every Nth frame within the window.
        pdb_path: Topology PDB, only needed for atom_selection.
        atom_selection: MDTraj selection string choosing atoms to keep.
        atom_indices: 0-based atom indices to keep (used when no
            selection is given). Empty keeps every atom.
        output_name: Output file name (".dcd" added if missing).
        platform: OS id of the bundled binary to run; None for this machine.
        engine: "binary" (VMD catdcd) or "builtin" (DCD only, in Python).
        input_type: Input format flag passed to catdcd (e.g. "dcd", "xtc").
        output_type: Output format passed to catdcd as -otype.
    """

    inputs: list[str]
    first: int | None = None
    last: int | None = None
    stride: int = 1
    pdb_path: str | None = None
    atom_selection: str = ""
    atom_indices: list[int] = []
    output_name: str = ""
    platform: str | None = None
    engine: str = "binary"
    input_type: str = "dcd"
    output_type: str = "dcd"


# Bundled VMD catdcd binaries live anywhere under server/verdantmol_api/bin, e.g. the
# catdcd-4.0b distribution's <ARCH>/bin/catdcd4.0/catdcd layout. Each
# file is matched to an OS by its VMD arch folder name, else its header.
BIN_DIR = Path(__file__).resolve().parent.parent / "bin"

PLATFORMS = {
    "macos-arm64": "macOS (Apple silicon)",
    "macos-x86_64": "macOS (Intel 64-bit)",
    "macos-i386": "macOS (Intel 32-bit, VMD MACOSXX86)",
    "macos-ppc": "macOS (PowerPC, VMD MACOSX)",
    "linux-x86_64": "Linux (x86-64, VMD LINUXAMD64)",
    "linux-x86": "Linux (32-bit, VMD LINUX)",
    "linux-arm64": "Linux (ARM64)",
    "windows-x86_64": "Windows (64-bit)",
    "windows-x86": "Windows (32-bit)",
    "solaris-x86_64": "Solaris (x86-64, VMD SOLARISX86_64)",
    "solaris-sparc64": "Solaris (SPARC, VMD SOLARIS2_64)",
}

VMD_ARCH = {
    "MACOSXARM64": "macos-arm64",
    "MACOSXX86_64": "macos-x86_64",
    "MACOSXX86": "macos-i386",
    "MACOSX": "macos-ppc",
    "LINUXAMD64": "linux-x86_64",
    "LINUX": "linux-x86",
    "LINUXARM64": "linux-arm64",
    "WIN64": "windows-x86_64",
    "WIN32": "windows-x86",
    "SOLARISX86_64": "solaris-x86_64",
    "SOLARIS2_64": "solaris-sparc64",
}


def _classify(path: Path) -> list[str]:
    """Platforms an executable is built for: its VMD arch folder, else
    its file header.

    Args:
        path: Candidate binary.

    Returns:
        Platform ids (empty if the file is not a recognised executable).
    """
    for part in reversed(path.parts):
        if part.upper() in VMD_ARCH:
            return [VMD_ARCH[part.upper()]]
    try:
        head = path.read_bytes()[:4096]
    except OSError:
        return []
    # Mach-O CPU type codes; the first four bytes are the Mach-O magic number.
    mac = {0x01000007: "macos-x86_64", 0x0100000C: "macos-arm64", 7: "macos-i386", 18: "macos-ppc"}
    if head[:4] in (b"\xcf\xfa\xed\xfe", b"\xce\xfa\xed\xfe") and len(head) >= 8:
        cpu = int.from_bytes(head[4:8], "little")
        return [mac[cpu]] if cpu in mac else []
    if head[:4] == b"\xfe\xed\xfa\xce":  # big-endian 32-bit (PowerPC)
        return ["macos-ppc"]
    if head[:4] == b"\xca\xfe\xba\xbe":  # universal
        n = int.from_bytes(head[4:8], "big")
        cpus = [int.from_bytes(head[8 + 20 * i : 12 + 20 * i], "big") for i in range(min(n, 8))]
        return [mac[c] for c in cpus if c in mac]
    if head[:4] == b"\x7fELF" and len(head) >= 20:
        machine = int.from_bytes(head[18:20], "little" if head[5] == 1 else "big")
        return {0x3E: ["linux-x86_64"], 0xB7: ["linux-arm64"], 3: ["linux-x86"]}.get(machine, [])
    if head[:2] == b"MZ" and len(head) >= 0x40:
        pe = int.from_bytes(head[0x3C:0x40], "little")
        if head[pe : pe + 4] == b"PE\x00\x00":
            machine = int.from_bytes(head[pe + 4 : pe + 6], "little")
            return {0x8664: ["windows-x86_64"], 0x14C: ["windows-x86"]}.get(machine, [])
    return []


def _binaries() -> dict[str, Path]:
    """Map each platform id to a bundled catdcd binary for it."""
    found: dict[str, Path] = {}
    if BIN_DIR.exists():
        for f in sorted(BIN_DIR.rglob("*")):
            if f.is_file() and f.name.lower() in ("catdcd", "catdcd.exe"):
                for plat in _classify(f):
                    found.setdefault(plat, f)
    return found


def _host_platform() -> str:
    """Platform id of the machine running the API."""
    system = {"Darwin": "macos", "Linux": "linux", "Windows": "windows"}.get(
        platform.system(), platform.system().lower()
    )
    machine = platform.machine().lower()
    arch = "arm64" if machine in ("arm64", "aarch64") else "x86_64"
    if machine in ("x86", "i386", "i686"):
        arch = "x86"
    return f"{system}-{arch}"


_RUN_CACHE: dict[str, tuple[bool, str]] = {}


def _runs_here(binary: Path) -> tuple[bool, str]:
    """Whether a binary actually starts on this machine (tried once).

    Args:
        binary: catdcd binary.

    Returns:
        (runs, reason) where reason explains a failure.
    """
    key = str(binary)
    if key not in _RUN_CACHE:
        try:
            binary.chmod(binary.stat().st_mode | 0o111)
            subprocess.run([key], capture_output=True, timeout=10)
            _RUN_CACHE[key] = (True, "")
        except OSError as e:
            _RUN_CACHE[key] = (False, e.strerror or str(e))
        # A binary that started but did not exit in time still runs here.
        except subprocess.TimeoutExpired:
            _RUN_CACHE[key] = (True, "")
    return _RUN_CACHE[key]


def _check_inputs(inputs: list[str]) -> list[Path]:
    """Validate that every input exists and is a DCD.

    Args:
        inputs: Absolute DCD paths.

    Returns:
        The paths as Path objects.

    Raises:
        HTTPException 400: If the list is empty, a file is missing, or
            a file is not a .dcd.
    """
    if not inputs:
        raise HTTPException(400, "Add at least one DCD file.")
    paths = [Path(p) for p in inputs]
    for p in paths:
        if not p.exists():
            raise HTTPException(400, f"File not found: {p}")
        if p.suffix.lower() != ".dcd":
            raise HTTPException(400, f"Not a DCD file: {p.name}")
    return paths


def _dcd_shape(path: Path) -> tuple[int, int]:
    """Frame and atom counts of one DCD, read from its header.

    Args:
        path: DCD file path.

    Returns:
        (n_frames, n_atoms).
    """
    with DCDTrajectoryFile(str(path), "r") as f:
        n_frames = len(f)
        # Read one frame only: the atom count is not in the length.
        xyz, _, _ = f.read(n_frames=1)
        n_atoms = xyz.shape[1] if xyz.size else 0
    return n_frames, n_atoms


@router.get("/catdcd/platforms")
def catdcd_platforms():
    """List OS choices, which have a bundled binary that runs here, and
    the detected OS.

    Returns:
        Dict with detected (platform id), bin_dir, and platforms
        (id, label, available, runnable, reason, binary).
    """
    bins = _binaries()
    out = []
    for pid, label in PLATFORMS.items():
        runs, reason = _runs_here(bins[pid]) if pid in bins else (False, "no binary bundled")
        out.append(
            {
                "id": pid,
                "label": label,
                "available": pid in bins,
                "runnable": runs,
                "reason": reason,
                "binary": str(bins[pid].relative_to(BIN_DIR)) if pid in bins else None,
            }
        )
    return {"detected": _host_platform(), "bin_dir": str(BIN_DIR), "platforms": out}


@router.post("/catdcd/info")
def catdcd_info(req: CatDcdInfoRequest):
    """Report frame and atom counts per file (like `catdcd -num`).

    Args:
        req: CatDcdInfoRequest.

    Returns:
        Dict with files (path, name, n_frames, n_atoms) and
        total_frames.
    """
    files = []
    for p in _check_inputs(req.inputs):
        n_frames, n_atoms = _dcd_shape(p)
        files.append({"path": str(p), "name": p.name, "n_frames": n_frames, "n_atoms": n_atoms})
    return {"files": files, "total_frames": sum(f["n_frames"] for f in files)}


@router.post("/catdcd/run")
def catdcd_run(req: CatDcdRequest):
    """Run catdcd: the bundled binary for req.platform, or the built-in
    equivalent when req.engine is "builtin".

    Args:
        req: CatDcdRequest.

    Returns:
        The written file (output_path, output_name), its frame and atom
        counts (n_frames, n_atoms), its size in MB (size_mb), the engine
        used and, for the binary, the exact command line (command).

    Raises:
        HTTPException 400: If no binary exists for the chosen OS, it
            can't run on this machine, or catdcd fails.
    """
    if req.engine == "builtin":
        if req.input_type != "dcd" or req.output_type != "dcd":
            raise HTTPException(400, "The built-in engine only reads and writes DCD.")
        return {**_builtin_run(req), "engine": "builtin", "command": None}
    return _binary_run(req)


def _binary_run(req: CatDcdRequest) -> dict:
    """Run the bundled VMD catdcd binary as a subprocess."""
    plat = req.platform or _host_platform()
    label = PLATFORMS.get(plat, plat)
    binary = _binaries().get(plat)
    if binary is None:
        raise HTTPException(
            400,
            f"No catdcd binary for {label} in {BIN_DIR}. Add one there, pick another OS, "
            "or use the built-in engine.",
        )
    runs, reason = _runs_here(binary)
    if not runs:
        raise HTTPException(
            400,
            f"The {label} catdcd binary can't run on this machine ({reason}). "
            "Pick another OS or use the built-in engine.",
        )
    paths = [Path(p) for p in req.inputs]
    if not paths:
        raise HTTPException(400, "Add at least one input file.")
    for p in paths:
        if not p.exists():
            raise HTTPException(400, f"File not found: {p}")

    name = req.output_name.strip() or f"{paths[0].stem}_catdcd"
    ext = "." + req.output_type
    if not name.lower().endswith(ext):
        name += ext
    out_path = OUTPUT_ROOT / Path(name).name

    # Build the catdcd command line; flags mirror catdcd's own (-i, -first, -last, -stride).
    cmd = [str(binary), "-o", str(out_path)]
    if req.output_type != "dcd":
        cmd += ["-otype", req.output_type]
    with tempfile.TemporaryDirectory() as tmp:
        atoms = _atom_subset(req)
        if atoms is not None:
            index_file = Path(tmp) / "index.txt"
            # catdcd -i reads 0-based atom indices from a whitespace-separated file.
            index_file.write_text(" ".join(str(int(i)) for i in atoms) + "\n")
            cmd += ["-i", str(index_file)]
        if req.first:
            cmd += ["-first", str(req.first)]
        if req.last:
            cmd += ["-last", str(req.last)]
        if req.stride and req.stride > 1:
            cmd += ["-stride", str(req.stride)]
        for p in paths:
            if req.input_type != "dcd":
                cmd.append(f"-{req.input_type}")
            cmd.append(str(p))
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
    log = (proc.stdout + proc.stderr).strip()
    if proc.returncode != 0 or not out_path.exists():
        raise HTTPException(400, f"catdcd failed (exit {proc.returncode}): {log[-1500:]}")

    n_frames, n_atoms = _dcd_shape(out_path) if req.output_type == "dcd" else (None, None)
    return {
        "output_path": str(out_path),
        "output_name": out_path.name,
        "n_frames": n_frames,
        "n_atoms": n_atoms,
        "size_mb": round(out_path.stat().st_size / 1e6, 2),
        "engine": "binary",
        "command": shlex.join(cmd),
        "log": log[-3000:],
    }


def _atom_subset(req: CatDcdRequest) -> np.ndarray | None:
    """0-based atom indices to keep, from a selection or explicit indices."""
    if req.atom_selection.strip():
        if not req.pdb_path or not Path(req.pdb_path).exists():
            raise HTTPException(400, "An atom selection needs a topology PDB.")
        top = md.load_topology(req.pdb_path)
        try:
            atoms = top.select(req.atom_selection.strip())
        except Exception as e:
            raise HTTPException(400, f"Bad atom selection: {e}") from e
        if len(atoms) == 0:
            raise HTTPException(400, "No atoms fit that selection.")
        return atoms
    if req.atom_indices:
        return np.array(sorted(set(req.atom_indices)), dtype=int)
    return None


def _builtin_run(req: CatDcdRequest) -> dict:
    """Join, slice, stride and optionally strip DCD files into one DCD.

    Args:
        req: CatDcdRequest.

    Returns:
        The written file (output_path, output_name), its frame and atom
        counts (n_frames, n_atoms) and its size in MB (size_mb).

    Raises:
        HTTPException 400: On missing files, mismatched atom counts, a
            bad frame window, or an empty atom selection.
    """
    paths = _check_inputs(req.inputs)
    shapes = [_dcd_shape(p) for p in paths]
    atom_counts = {n_atoms for _, n_atoms in shapes}
    if len(atom_counts) != 1:
        detail = ", ".join(f"{p.name}: {n} atoms" for p, (_, n) in zip(paths, shapes, strict=True))
        raise HTTPException(400, f"All DCDs must have the same atom count ({detail}).")
    n_atoms_in = atom_counts.pop()
    total = sum(n for n, _ in shapes)

    first = max(1, req.first or 1)
    last = min(total, req.last or total)
    stride = max(1, req.stride)
    if first > last:
        raise HTTPException(400, f"Empty frame window: first {first} > last {last} (of {total}).")

    atoms: np.ndarray | None = None
    if req.atom_selection.strip():
        if not req.pdb_path or not Path(req.pdb_path).exists():
            raise HTTPException(400, "An atom selection needs a topology PDB.")
        top = md.load_topology(req.pdb_path)
        if top.n_atoms != n_atoms_in:
            raise HTTPException(400, f"Topology has {top.n_atoms} atoms but the DCDs have {n_atoms_in}.")
        try:
            atoms = top.select(req.atom_selection.strip())
        except Exception as e:
            raise HTTPException(400, f"Bad atom selection: {e}") from e
        if len(atoms) == 0:
            raise HTTPException(400, "No atoms fit that selection.")
    elif req.atom_indices:
        atoms = np.array(sorted(set(req.atom_indices)), dtype=int)
        if atoms[0] < 0 or atoms[-1] >= n_atoms_in:
            raise HTTPException(400, f"Atom indices must be between 0 and {n_atoms_in - 1}.")

    name = req.output_name.strip() or f"{paths[0].stem}_catdcd"
    if not name.lower().endswith(".dcd"):
        name += ".dcd"
    out_path = OUTPUT_ROOT / Path(name).name

    written = 0
    global_idx = 0  # 1-based index of the next frame over all inputs
    # Stream one frame at a time so inputs larger than memory work; frames are counted over all
    # inputs together.
    with DCDTrajectoryFile(str(out_path), "w", force_overwrite=True) as out:
        for p in paths:
            with DCDTrajectoryFile(str(p), "r") as f:
                while True:
                    xyz, lengths, angles = f.read(n_frames=1)
                    if xyz.shape[0] == 0:
                        break
                    global_idx += 1
                    if global_idx < first:
                        continue
                    if global_idx > last:
                        break
                    if (global_idx - first) % stride:
                        continue
                    if atoms is not None:
                        xyz = xyz[:, atoms, :]
                    # Keep the unit cell only when the input has one (zero lengths mean no box).
                    has_box = lengths is not None and np.all(lengths > 0)
                    out.write(
                        xyz,
                        cell_lengths=lengths if has_box else None,
                        cell_angles=angles if has_box else None,
                    )
                    written += 1
            if global_idx > last:
                break

    return {
        "output_path": str(out_path),
        "output_name": out_path.name,
        "n_frames": written,
        "n_atoms": int(len(atoms)) if atoms is not None else n_atoms_in,
        "size_mb": round(out_path.stat().st_size / 1e6, 2),
    }
