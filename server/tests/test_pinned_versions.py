"""Every dependency is pinned exactly, the lock files agree with each other and
with the README table, and what is installed matches the locks.

Fails when a package drifts (an unpinned range, a hand-installed upgrade, a
lock edited without the README, ...). The checks on installed packages skip a
part that is not installed (no node_modules, no MD engine environment).
"""

import json
import re
import sys
import tomllib
from importlib import metadata
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SERVER, WEB, ENGINE = ROOT / "server", ROOT / "web", ROOT / "md-engine"
CONDA_LOCK = ENGINE / "conda-osx-arm64.lock"
ENGINE_ENV = ENGINE / ".conda-env"


def uv_lock() -> dict[str, set[str]]:
    """Map each package in server/uv.lock to its locked version(s)."""
    data = tomllib.loads((SERVER / "uv.lock").read_text())
    out: dict[str, set[str]] = {}
    for pkg in data["package"]:
        if "version" in pkg and "registry" in pkg.get("source", {}):
            out.setdefault(pkg["name"], set()).add(pkg["version"])
    return out


def conda_lock() -> dict[str, tuple[str, str]]:
    """Map each conda package in the explicit lock to (version, build)."""
    out = {}
    for line in CONDA_LOCK.read_text().splitlines():
        if line.startswith("https://"):
            stem = line.split("#")[0].rsplit("/", 1)[1].removesuffix(".conda").removesuffix(".tar.bz2")
            name, version, build = stem.rsplit("-", 2)
            out[name] = (version, build)
    return out


def engine_yml() -> tuple[dict[str, str], dict[str, str]]:
    """Conda pins (name=version) and pip pins (name==version) of environment.yml."""
    conda, pip = {}, {}
    for line in (ENGINE / "environment.yml").read_text().splitlines():
        line = line.split("#")[0].strip()
        if not line.startswith("- ") or line in ("- pip:", "- conda-forge", "- bioconda"):
            continue
        spec = line[2:].strip()
        if "==" in spec:
            name, version = spec.split("==")
            pip[name] = version
        else:
            assert re.fullmatch(r"[A-Za-z0-9_.-]+=[A-Za-z0-9_.]+", spec), f"not an exact pin: {spec}"
            name, version = spec.split("=")
            conda[name] = version
    return conda, pip


def package_lock() -> dict:
    return json.loads((WEB / "package-lock.json").read_text())["packages"]


def pkasolver_commit() -> str:
    text = (SERVER / "scripts" / "fetch_pkasolver.sh").read_text()
    return re.search(r"^COMMIT=([0-9a-f]{40})$", text, re.M).group(1)


def norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


# ---------------------------------------------------------------- Python API


def test_python_dependencies_are_pinned_exactly():
    project = tomllib.loads((SERVER / "pyproject.toml").read_text())
    specs = list(project["project"]["dependencies"])
    for extra in project["project"]["optional-dependencies"].values():
        specs += [s for s in extra if s != "pkasolver"]  # pinned by git commit instead
    for group in project["dependency-groups"].values():
        specs += group
    loose = [s for s in specs if not re.fullmatch(r"[A-Za-z0-9_.\-\[\]]+==[A-Za-z0-9_.]+", s)]
    assert not loose, f"pin these with ==: {loose}"


def test_python_pins_match_uv_lock():
    project = tomllib.loads((SERVER / "pyproject.toml").read_text())
    lock = uv_lock()
    specs = list(project["project"]["dependencies"]) + project["project"]["optional-dependencies"]["pymol"]
    for spec in specs:
        name, version = spec.split("==")
        assert lock[norm(name.split("[")[0])] == {version}, spec


def test_python_version_matches_pin():
    pinned = (SERVER / ".python-version").read_text().strip()
    running = ".".join(map(str, sys.version_info[:3]))
    assert running == pinned, f"API runs Python {running}, pinned {pinned} (server/.python-version)"


def test_installed_python_packages_match_uv_lock():
    lock = uv_lock()
    drift = []
    for dist in metadata.distributions():
        name = norm(dist.metadata["Name"])
        if name in lock and dist.version not in lock[name]:
            drift.append(f"{name} {dist.version} (lock: {', '.join(sorted(lock[name]))})")
    assert not drift, "installed packages differ from uv.lock; run `uv sync --locked`: " + "; ".join(drift)


def test_vendored_pkasolver_is_at_pinned_commit():
    head = SERVER / ".vendor" / "pkasolver" / ".git" / "HEAD"
    if not head.exists():
        pytest.skip("pkasolver not fetched")
    assert head.read_text().strip() == pkasolver_commit()


# ---------------------------------------------------------------- web app


def test_web_dependencies_are_pinned_and_locked():
    pkg = json.loads((WEB / "package.json").read_text())
    lock = package_lock()
    root = lock[""]
    for field in ("dependencies", "devDependencies"):
        for name, version in pkg[field].items():
            assert re.fullmatch(r"\d+\.\d+\.\d+", version), f"pin {name} exactly, not {version}"
            assert root[field][name] == version, f"package-lock.json root out of date for {name}"
            assert lock[f"node_modules/{name}"]["version"] == version, name


def test_installed_web_packages_match_lock():
    if not (WEB / "node_modules").exists():
        pytest.skip("web packages not installed")
    drift = []
    for key, entry in package_lock().items():
        manifest = WEB / key / "package.json"
        if key and "version" in entry and manifest.exists():
            installed = json.loads(manifest.read_text())["version"]
            if installed != entry["version"]:
                drift.append(f"{key} {installed} (lock: {entry['version']})")
    assert not drift, "node_modules differs from package-lock.json; run `npm ci`: " + "; ".join(drift)


# ---------------------------------------------------------------- MD engine


def test_engine_yml_pins_match_conda_lock():
    conda, _ = engine_yml()
    lock = conda_lock()
    for name, version in conda.items():
        assert lock[name][0] == version, f"{name}: environment.yml {version}, lock {lock[name][0]}"


def test_installed_engine_matches_conda_lock():
    if not (ENGINE_ENV / "conda-meta").exists():
        pytest.skip("MD engine environment not created")
    installed = {}
    for meta in (ENGINE_ENV / "conda-meta").glob("*.json"):
        info = json.loads(meta.read_text())
        installed[info["name"]] = (info["version"], info["build"])
    lock = conda_lock()
    drift = sorted(set(installed.items()) ^ set(lock.items()))
    assert not drift, f"MD engine environment differs from {CONDA_LOCK.name}: {drift}"
    _, pip = engine_yml()
    site = next((ENGINE_ENV / "lib").glob("python3*/site-packages"))
    dists = [d.name.removesuffix(".dist-info").split("-", 1) for d in site.glob("*.dist-info")]
    for name, version in pip.items():
        found = [v for d, v in dists if norm(d) == norm(name)]
        assert found == [version], f"MD engine pip package {name}: installed {found}, pinned {version}"


# ---------------------------------------------------------------- README table


def readme_rows() -> list[tuple[str, str, str]]:
    text = (ROOT / "server" / "README.md").read_text()
    table = text.split("<!-- pinned-versions -->")[1].split("<!-- /pinned-versions -->")[0]
    rows = []
    for line in table.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 4 and cells[1].startswith("`"):
            rows.append((cells[1].split("`")[1], cells[2], cells[3].strip("`")))
    return rows


def locked_version(name: str, where: str) -> str:
    if where == "server/uv.lock":
        (version,) = uv_lock()[norm(name)]
        return version
    if where == "md-engine/conda-osx-arm64.lock":
        return conda_lock()[name][0]
    if where == "md-engine/environment.yml":
        return engine_yml()[1][name]
    if where == "web/package-lock.json":
        return package_lock()[f"node_modules/{name}"]["version"]
    if where in ("server/.python-version", "web/.nvmrc"):
        return (ROOT / where).read_text().strip()
    if where == "server/scripts/fetch_pkasolver.sh":
        return pkasolver_commit()[:7]
    raise AssertionError(f"unknown lock file {where}")


def test_readme_table_matches_locks():
    rows = readme_rows()
    assert len(rows) >= 20
    wrong = [(n, v, w, locked_version(n, w)) for n, v, w in rows if locked_version(n, w) != v]
    assert not wrong, f"README pinned-versions table is stale (name, README, file, locked): {wrong}"
