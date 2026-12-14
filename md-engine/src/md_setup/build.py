"""Build an OpenMM simulation folder from a prepared system.

Takes a prepared receptor PDB (protonated, with hydrogens) and an
optional ligand SDF, parameterises them with openmmforcefields'
SystemGenerator, solvates, and writes a self-contained run folder:

    system.pdb        solvated starting structure
    system.xml        serialised OpenMM System (force field applied)
    md_config.json    protocol settings read by run_md.py
    run_md.py         the simulation script (minimise, heat, equilibrate, produce)
    environment.yml   conda environment to run it elsewhere
    README.md         how to run it

The build step is where most failures happen (missing parameters,
non-standard residues), so errors are turned into plain messages.
"""

from __future__ import annotations

import json
import shutil
import time
from pathlib import Path

import openmm
import openmm.app as app
import openmm.unit as u

HERE = Path(__file__).resolve().parent

PROTEIN_FF = {
    "amber14": ["amber14-all.xml"],
    "amber19": ["amber/protein.ff19SB.xml", "amber/DNA.OL15.xml", "amber/RNA.OL3.xml"],
    "charmm36": ["charmm36.xml"],
}
WATER_FF = {
    ("amber14", "tip3p"): ["amber14/tip3pfb.xml"],
    ("amber14", "opc"): ["amber14/opc.xml"],
    ("amber14", "tip4pew"): ["amber14/tip4pew.xml"],
    ("amber19", "tip3p"): ["amber/tip3p_standard.xml", "amber/tip3p_HFE_multivalent.xml"],
    ("amber19", "opc"): ["amber/opc_standard.xml"],
    ("amber19", "tip4pew"): ["amber/tip4pew_standard.xml"],
    ("charmm36", "tip3p"): ["charmm36/water.xml"],
}
WATER_MODEL = {"tip3p": "tip3p", "opc": "opc", "tip4pew": "tip4pew"}
LIGAND_FF = {"openff": "openff-2.2.0", "gaff2": "gaff-2.11"}

DEFAULTS = {
    "protein_ff": "amber14",
    "water": "tip3p",
    "ligand_ff": "openff",
    "box_shape": "dodecahedron",
    "padding_nm": 1.0,
    "ionic_strength_m": 0.15,
    "keep_crystal_waters": True,
    "temperature_k": 300.0,
    "pressure_bar": 1.0,
    "timestep_fs": 4.0,
    "hmr": True,
    "cutoff_nm": 1.0,
    "min_steps": 5000,
    "heat_ps": 100.0,
    "equil_ns": 1.0,
    "restraint_k": 1000.0,
    "production_ns": 100.0,
    "report_ps": 100.0,
    "checkpoint_ps": 1000.0,
    "platform": "auto",
    "precision": "mixed",
}


class BuildError(Exception):
    """A user-facing problem building the system."""


def _load_ligands(sdf: str | None):
    """OpenFF molecules from the ligand SDF (one per record), or [] without one.

    OpenFF is imported here so the engine starts without loading it.
    """
    if not sdf:
        return []
    from openff.toolkit import Molecule

    try:
        mols = Molecule.from_file(sdf, allow_undefined_stereo=True)
    except Exception as e:  # noqa: BLE001
        raise BuildError(f"Could not read the ligand SDF: {e}") from e
    return mols if isinstance(mols, list) else [mols]


def build(receptor_pdb: str, ligand_sdf: str | None, out_dir: str, options: dict) -> dict:
    """Parameterise, solvate and write the run folder.

    Args:
        receptor_pdb: Prepared receptor PDB (with hydrogens).
        ligand_sdf: Optional ligand SDF in its bound pose.
        out_dir: Folder to write (created; existing files overwritten).
        options: Settings overriding DEFAULTS.

    Returns:
        Summary dict: n_atoms, n_waters, n_ions, box_nm, charge,
        ligands, files, build_seconds.

    Raises:
        BuildError: With a message the user can act on.
    """
    t0 = time.time()
    cfg = {**DEFAULTS, **{k: v for k, v in options.items() if v is not None}}
    pff, water = cfg["protein_ff"], cfg["water"]
    if pff not in PROTEIN_FF:
        raise BuildError(f"Unknown protein force field {pff!r}.")
    if (pff, water) not in WATER_FF:
        raise BuildError(f"{water.upper()} water isn't available with {pff}; pick another.")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    # OpenFF and openmmforcefields are slow to import, so they load only when a build runs.
    from openff.toolkit import Topology as OFFTopology
    from openmmforcefields.generators import SystemGenerator

    pdb = app.PDBFile(receptor_pdb)
    modeller = app.Modeller(pdb.topology, pdb.positions)
    if not cfg["keep_crystal_waters"]:
        modeller.delete([r for r in modeller.topology.residues() if r.name in ("HOH", "WAT")])

    ligands = _load_ligands(ligand_sdf)
    for mol in ligands:
        top = OFFTopology.from_molecules([mol]).to_openmm()
        pos = mol.conformers[0].to_openmm()
        modeller.add(top, pos)

    constraints = app.HBonds
    # Hydrogen mass repartitioning (3 amu) allows the 4 fs timestep with H-bond constraints.
    hmass = 3.0 * u.amu if cfg["hmr"] else None
    gen = SystemGenerator(
        forcefields=PROTEIN_FF[pff] + WATER_FF[(pff, water)],
        small_molecule_forcefield=LIGAND_FF[cfg["ligand_ff"]],
        molecules=ligands,
        forcefield_kwargs={
            "constraints": constraints,
            "rigidWater": True,
            **({"hydrogenMass": hmass} if hmass else {}),
        },
        periodic_forcefield_kwargs={
            "nonbondedMethod": app.PME,
            "nonbondedCutoff": cfg["cutoff_nm"] * u.nanometer,
        },
    )

    try:
        # Solvate with water and enough ions to neutralise the system and reach the ionic strength.
        modeller.addSolvent(
            gen.forcefield,
            model=WATER_MODEL[water],
            padding=cfg["padding_nm"] * u.nanometer,
            boxShape="dodecahedron" if cfg["box_shape"] == "dodecahedron" else "cube",
            ionicStrength=cfg["ionic_strength_m"] * u.molar,
            neutralize=True,
        )
        system = gen.create_system(modeller.topology, molecules=ligands)
    except ValueError as e:
        msg = str(e)
        # OpenMM names the residue it has no parameters for; pass that name on in plain words.
        if "No template found" in msg:
            raise BuildError(
                "A residue has no force field parameters: "
                + msg.split("No template found for residue")[-1].split(".")[0].strip()
                + ". Usually a metal, cofactor, covalent ligand or non-standard residue; "
                "remove it from the receptor PDB or supply it as a ligand SDF."
            ) from e
        raise BuildError(msg) from e

    with open(out / "system.pdb", "w") as f:
        app.PDBFile.writeFile(modeller.topology, modeller.positions, f, keepIds=True)
    (out / "system.xml").write_text(openmm.XmlSerializer.serialize(system))

    # Solute heavy atoms are restrained during heating/equilibration.
    solute = [
        a.index
        for a in modeller.topology.atoms()
        if a.residue.name not in ("HOH", "WAT", "NA", "CL", "K", "Na+", "Cl-")
        and a.element is not None
        and a.element.symbol != "H"
    ]
    cfg["restrained_atoms"] = solute
    cfg["n_atoms"] = modeller.topology.getNumAtoms()
    (out / "md_config.json").write_text(json.dumps(cfg, indent=1))
    shutil.copy(HERE / "run_md.py", out / "run_md.py")
    shutil.copy(HERE / "environment.yml", out / "environment.yml")
    (out / "README.md").write_text(_readme(cfg))

    names = [r.name for r in modeller.topology.residues()]
    vecs = modeller.topology.getPeriodicBoxVectors()
    # Net charge of the built system, summed over the nonbonded particle charges (should be ~0).
    charge = sum(
        f.getParticleParameters(i)[0].value_in_unit(u.elementary_charge)
        for f in system.getForces()
        if isinstance(f, openmm.NonbondedForce)
        for i in range(f.getNumParticles())
    )
    return {
        "n_atoms": cfg["n_atoms"],
        "n_waters": sum(n in ("HOH", "WAT") for n in names),
        "n_ions": sum(n in ("NA", "CL") for n in names),
        "box_nm": [round(vecs[i][i].value_in_unit(u.nanometer), 2) for i in range(3)],
        "charge": round(charge, 3),
        "ligands": [m.to_smiles(explicit_hydrogens=False) for m in ligands],
        "out_dir": str(out),
        "files": sorted(p.name for p in out.iterdir()),
        "build_seconds": round(time.time() - t0, 1),
    }


def _readme(cfg: dict) -> str:
    """README.md text for the run folder: the settings used and how to run it elsewhere."""
    return f"""# OpenMM simulation (generated by VerdantMol)

Protein force field {cfg["protein_ff"]}, water {cfg["water"]}, ligand {cfg["ligand_ff"]}.
{cfg["temperature_k"]} K, {cfg["pressure_bar"]} bar, {cfg["timestep_fs"]} fs timestep
(hydrogen mass repartitioning {"on" if cfg["hmr"] else "off"}).

Stages: minimise ({cfg["min_steps"]} steps) -> heat NVT ({cfg["heat_ps"]} ps, restrained)
-> equilibrate NPT ({cfg["equil_ns"]} ns, restraints eased off) -> production
({cfg["production_ns"]} ns).

## Run

    conda env create -f environment.yml -n verdantmol-md
    conda activate verdantmol-md
    python run_md.py                  # platform from md_config.json ("auto")
    python run_md.py --platform CUDA  # e.g. on an NVIDIA GPU

Re-running continues from the last checkpoint. Outputs: production.dcd
(trajectory), *.log (energies, speed), checkpoint.chk, final.pdb.
Edit md_config.json to change lengths or reporting without rebuilding.
"""


def dry_run(out_dir: str, steps: int = 1000, min_iterations: int = 500) -> dict:
    """Minimise briefly and run a few MD steps to check the system is stable.

    Args:
        out_dir: A folder written by build().
        steps: MD steps to time.
        min_iterations: Minimisation iterations.

    Returns:
        Dict with platform, energies (kJ/mol), temperature, ns_per_day and
        estimated production hours.
    """
    import sys

    sys.path.insert(0, str(Path(out_dir)))
    import importlib

    run_md = importlib.import_module("run_md")
    importlib.reload(run_md)
    out = Path(out_dir)
    cfg = json.loads((out / "md_config.json").read_text())
    sim, platform = run_md.make_simulation(out, cfg, cfg.get("platform", "auto"))
    e0 = sim.context.getState(getEnergy=True).getPotentialEnergy().value_in_unit(u.kilojoule_per_mole)
    sim.minimizeEnergy(maxIterations=min_iterations)
    e1 = sim.context.getState(getEnergy=True).getPotentialEnergy().value_in_unit(u.kilojoule_per_mole)
    sim.context.setVelocitiesToTemperature(cfg["temperature_k"] * u.kelvin)
    sim.step(50)  # warm-up (kernel compilation)
    t = time.time()
    sim.step(steps)
    dt = time.time() - t
    st = sim.context.getState(getEnergy=True)
    e2 = st.getPotentialEnergy().value_in_unit(u.kilojoule_per_mole)
    ke = st.getKineticEnergy().value_in_unit(u.kilojoule_per_mole)
    dof = 3 * sim.system.getNumParticles() - sim.system.getNumConstraints() - 3
    temp = 2 * ke / (dof * 0.00831446261815324)
    ns_day = steps * cfg["timestep_fs"] * 1e-6 / dt * 86400
    stable = all(abs(x) < 1e12 for x in (e1, e2)) and e2 == e2 and temp < 2000
    return {
        "platform": platform,
        "energy_initial": round(e0, 1),
        "energy_minimised": round(e1, 1),
        "energy_after_md": round(e2, 1),
        "temperature_k": round(temp, 1),
        "steps": steps,
        "ns_per_day": round(ns_day, 1),
        "production_hours": round(cfg["production_ns"] / ns_day * 24, 1) if ns_day else None,
        "stable": bool(stable),
    }
