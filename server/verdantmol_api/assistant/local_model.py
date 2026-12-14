"""The optional local model: Gemma 4 E2B (instruction-tuned, 4-bit GGUF).

Nothing here is installed with VerdantMol. The person using the app:
1. installs the runtime once (llama-cpp-python, the "assistant" extra), and
2. presses Download in the app, which fetches the model file from Hugging
   Face into their own cache folder (never into the repository).
After that, questions are answered on this computer with no network use.
"""

import hashlib
import json
import os
import subprocess
import sys
import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ModelSpec:
    """Where the local model file comes from, how to verify it, and its licence."""

    name: str
    repo: str
    revision: str  # a pinned commit, so the file can't change under us
    filename: str
    size: int  # bytes
    sha256: str
    licence: str
    licence_url: str
    card_url: str

    @property
    def url(self) -> str:
        """Download address of the file at the pinned revision."""
        return f"https://huggingface.co/{self.repo}/resolve/{self.revision}/{self.filename}"


MODEL = ModelSpec(
    name="Gemma 4 E2B instruct (4-bit)",
    repo="ggml-org/gemma-4-E2B-it-GGUF",
    revision="2a8538c2e2d4687953a86c422c7c623cfd022880",
    filename="gemma-4-E2B-it-Q4_0.gguf",
    size=2_841_481_184,
    sha256="8e30dff3ac4c8434c49a7036fa15564bdbb6044e42bf04550bf1a096ad7e6a52",
    licence="Apache 2.0",
    licence_url="https://www.apache.org/licenses/LICENSE-2.0",
    card_url="https://huggingface.co/google/gemma-4-E2B-it",
)

# Where downloaded models live: the user's cache, outside the repository.
MODELS_DIR = Path(
    os.environ.get("VERDANTMOL_MODELS", str(Path.home() / ".cache" / "verdantmol" / "models"))
).expanduser()

# How long one answer may take before we stop and say so.
TIMEOUT_S = float(os.environ.get("VERDANTMOL_ASSISTANT_TIMEOUT", "120"))
MAX_TOKENS = 400


def model_path() -> Path:
    """Where the downloaded model file is kept."""
    return MODELS_DIR / MODEL.filename


def runtime_installed() -> bool:
    """Is llama-cpp-python importable? Checked without importing it (slow)."""
    import importlib.util

    return importlib.util.find_spec("llama_cpp") is not None


def model_installed() -> bool:
    """Whether the model file is present at its full expected size."""
    p = model_path()
    return p.is_file() and p.stat().st_size == MODEL.size


def status() -> dict:
    """What the settings panel shows about the local model and its runtime."""
    return {
        "name": MODEL.name,
        "file": MODEL.filename,
        "size": MODEL.size,
        "licence": MODEL.licence,
        "licence_url": MODEL.licence_url,
        "card_url": MODEL.card_url,
        "source": f"huggingface.co/{MODEL.repo}",
        "folder": str(MODELS_DIR),
        "runtime_installed": runtime_installed(),
        "model_installed": model_installed(),
        "downloading": _download_running.is_set(),
    }


# ── Download ────────────────────────────────────────────────────────────

_cancel = threading.Event()
_download_running = threading.Event()
CHUNK = 1 << 20


def cancel_download() -> None:
    """Ask a running download to stop at its next chunk."""
    _cancel.set()


def _stream(url: str) -> Iterator[bytes]:
    """Yield the file at `url` in CHUNK-sized pieces, following redirects."""
    import httpx

    with httpx.stream("GET", url, follow_redirects=True, timeout=httpx.Timeout(30.0, read=60.0)) as r:
        r.raise_for_status()
        yield from r.iter_bytes(CHUNK)


def download(
    _params: dict, report: Callable[[dict], None], fetch: Callable[[str], Iterator[bytes]] = _stream
) -> dict:
    """Fetch the model file, check its size and SHA-256, then move it into place.

    Background task "assistant_download"; reports {"done": bytes, "total": bytes}.
    """
    if model_installed():
        return {"installed": True, "already": True}
    if _download_running.is_set():
        raise RuntimeError("A download is already running.")
    _download_running.set()
    _cancel.clear()
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    part = model_path().with_suffix(".part")
    digest = hashlib.sha256()
    done = 0
    try:
        with open(part, "wb") as out:
            for chunk in fetch(MODEL.url):
                if _cancel.is_set():
                    raise RuntimeError("Download cancelled.")
                out.write(chunk)
                digest.update(chunk)
                done += len(chunk)
                if done > MODEL.size:
                    raise RuntimeError("The download is larger than expected; stopped.")
                report({"done": done, "total": MODEL.size})
        if done != MODEL.size or digest.hexdigest() != MODEL.sha256:
            raise RuntimeError("The downloaded file doesn't match the expected checksum; it was deleted.")
        part.replace(model_path())
        return {"installed": True, "already": False}
    except Exception:
        part.unlink(missing_ok=True)
        raise
    finally:
        _download_running.clear()


def delete_model() -> None:
    """Delete the model file and release a loaded copy."""
    model_path().unlink(missing_ok=True)
    unload()


# ── Answering ───────────────────────────────────────────────────────────

# The model runs in a separate process (local_worker.py): if the runtime
# crashes (a native library can abort the whole process), only that process
# dies and the API keeps running; a timeout simply kills it. Loading is quick
# because the model file is memory-mapped.
# Off the GPU by default: llama.cpp's Metal backend lacks a kernel this model
# needs on some Macs (it aborted on an Apple M2), and on the CPU an answer
# still takes only seconds. VERDANTMOL_ASSISTANT_GPU=1 tries the GPU.
USE_GPU = os.environ.get("VERDANTMOL_ASSISTANT_GPU", "0") == "1"
_lock = threading.Lock()


def _check_ready() -> None:
    """RuntimeError unless both the runtime and the model file are installed."""
    if not runtime_installed():
        raise RuntimeError("The local AI runtime (llama-cpp-python) is not installed.")
    if not model_installed():
        raise RuntimeError("The local model has not been downloaded yet.")


def unload() -> None:
    """Nothing stays loaded between questions (kept for callers that free memory)."""


def generate(system: str, user: str, schema: dict) -> str:
    """Answer with the local model, held to `schema` while it writes.

    Raises:
        TimeoutError: no complete answer within TIMEOUT_S.
        RuntimeError: runtime or model missing, or the model process failed.
    """
    _check_ready()
    job = {
        "model_path": str(model_path()),
        "system": system,
        "user": user,
        "schema": schema,
        "max_tokens": MAX_TOKENS,
        "gpu": USE_GPU,
    }
    with _lock:  # one answer at a time: each needs ~3 GB of memory
        try:
            done = subprocess.run(
                [sys.executable, "-m", "verdantmol_api.assistant.local_worker"],
                input=json.dumps(job),
                capture_output=True,
                text=True,
                timeout=TIMEOUT_S,
                cwd=str(Path(__file__).resolve().parents[2]),
            )
        except subprocess.TimeoutExpired as e:
            raise TimeoutError(
                f"The local model took longer than {TIMEOUT_S:.0f} s. Try a shorter question, or rules mode."
            ) from e
    if done.returncode != 0:
        tail = (done.stderr or "").strip().splitlines()[-1:] or ["no details"]
        raise RuntimeError(f"The local model stopped unexpectedly ({tail[0][:200]}).")
    return done.stdout
