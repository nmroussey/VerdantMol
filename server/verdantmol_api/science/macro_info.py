"""Macromolecule page: composition, charge, hydropathy, structure checks,
binding site and PROPKA pKa values for the loaded system."""

from __future__ import annotations

import os
import tempfile

import mdtraj as md
import numpy as np
from scipy.optimize import brentq

from verdantmol_api.science.structure import dssp

NM_TO_A = 10.0
SOLVENT = {"HOH", "WAT", "SOL", "TIP3", "TIP3P", "TIP4P", "SPC", "T3P"}
IONS = {"NA", "CL", "K", "MG", "CA", "ZN", "SOD", "CLA", "POT", "CAL", "MN", "FE", "LI", "RB", "CS"}

# Average residue masses in Da (amino acid minus one water); one water is added back per chain.
RESIDUE_MASS = {
    "A": 71.0788, "R": 156.1875, "N": 114.1038, "D": 115.0886, "C": 103.1388, "E": 129.1155,
    "Q": 128.1307, "G": 57.0519, "H": 137.1411, "I": 113.1594, "L": 113.1594, "K": 128.1741,
    "M": 131.1926, "F": 147.1766, "P": 97.1167, "S": 87.0782, "T": 101.1051, "W": 186.2132,
    "Y": 163.1760, "V": 99.1326,
}  # fmt: skip
WATER = 18.01528

# Kyte & Doolittle (1982) hydropathy; GRAVY is the mean over the sequence.
KYTE_DOOLITTLE = {
    "A": 1.8, "R": -4.5, "N": -3.5, "D": -3.5, "C": 2.5, "Q": -3.5, "E": -3.5, "G": -0.4, "H": -3.2,
    "I": 4.5, "L": 3.8, "K": -3.9, "M": 1.9, "F": 2.8, "P": -1.6, "S": -0.8, "T": -0.7, "W": -0.9,
    "Y": -1.3, "V": 4.2,
}  # fmt: skip

# Side-chain and terminal pKa values from Stryer, Biochemistry (textbook table).
PKA_SET_NAME = "Stryer (Biochemistry) textbook pKa values; disulfide cysteines excluded"
PKA = {"Nterm": 8.0, "Cterm": 3.1, "K": 10.0, "R": 12.5, "H": 6.0, "D": 4.1, "E": 4.1, "C": 8.3, "Y": 10.9}

# Common post-translational modification residue names.
PTM = {
    "SEP": ("Phosphoserine", "phosphorylation"), "TPO": ("Phosphothreonine", "phosphorylation"),
    "PTR": ("Phosphotyrosine", "phosphorylation"), "MLY": ("N,N-dimethyllysine", "methylation"),
    "MLZ": ("N-methyllysine", "methylation"), "M3L": ("N,N,N-trimethyllysine", "methylation"),
    "ALY": ("N-acetyllysine", "acetylation"), "HYP": ("4-hydroxyproline", "hydroxylation"),
    "CSO": ("S-hydroxycysteine", "oxidation"), "MSE": ("Selenomethionine", "selenation"),
    "NAG": ("N-acetylglucosamine", "glycosylation"), "PCA": ("Pyroglutamic acid", "cyclisation"),
}  # fmt: skip

ACIDS = {"ASP", "GLU", "TYR", "CYS", "C-"}
BASES = {"LYS", "ARG", "HIS", "N+"}


def net_charge(seq: str, ph: float) -> float:
    """Henderson–Hasselbalch sum of fractional charges at this pH."""
    pos = 1 / (1 + 10 ** (ph - PKA["Nterm"])) + sum(1 / (1 + 10 ** (ph - PKA[c])) for c in seq if c in "KRH")
    neg = 1 / (1 + 10 ** (PKA["Cterm"] - ph)) + sum(1 / (1 + 10 ** (PKA[c] - ph)) for c in seq if c in "DECY")
    return pos - neg


def _kind(res) -> str:
    """Residue category for the composition table: protein, nucleic, ion or ligand."""
    if res.is_protein:
        return "protein"
    if res.is_nucleic:
        return "nucleic"
    if res.name.upper() in IONS:
        return "ion"
    return "ligand"


def _phi_outliers(frame: md.Trajectory) -> float:
    """Share of residues with φ > 0° (left-handed region), termini excluded."""
    _, phi = md.compute_phi(frame)
    return float(100 * (np.degrees(phi[0]) > 0).mean()) if phi.size else 0.0


def macro_report(pdb_path: str, dcd_path: str | None, ligand: str = "") -> dict:
    """Macromolecule page report, mostly from the first frame.

    Covers composition, sequence, average mass, isoelectric point, net
    charge at pH 7.4, GRAVY hydrophobicity, mean radius of gyration over
    the frames, Ramachandran outliers, modified residues, disulfide bonds
    and secondary structure. When a ligand name is given, the residues
    within 4.5 Å of it are listed too.
    """
    ref = md.load(pdb_path)
    top = ref.topology
    traj = md.load(dcd_path, top=ref) if dcd_path else ref
    frame0 = traj[0]
    keep = [r for r in top.residues if r.name.upper() not in SOLVENT and r.name.upper() not in IONS]
    chains = {r.chain.index for r in keep}
    protein = [r for r in keep if r.is_protein]
    seq = "".join(r.code for r in protein if r.code in RESIDUE_MASS)
    n_chains_protein = len({r.chain.index for r in protein}) or 1

    # Disulfides: cysteine sulfur pairs closer than 2.5 Å (an S–S bond is ~2.05 Å).
    # MDTraj renames Amber's CYX to CYS on load, so match both names.
    sg = [a.index for a in top.atoms if a.residue.name in ("CYS", "CYX") and a.name == "SG"]
    disulfides = []
    bonded: set[int] = set()  # residue indices of cysteines in an S–S bond
    for i, a in enumerate(sg):
        for b in sg[i + 1 :]:
            dist = float(np.linalg.norm(frame0.xyz[0, a] - frame0.xyz[0, b]) * NM_TO_A)
            if dist <= 2.5:
                bonded |= {top.atom(a).residue.index, top.atom(b).residue.index}
                disulfides.append(
                    {
                        "a": f"CYX{top.atom(a).residue.resSeq}",
                        "b": f"CYX{top.atom(b).residue.resSeq}",
                        "distance": round(dist, 2),
                    }
                )

    # Disulfide-bonded cysteines have no free thiol, so they do not titrate.
    titratable = "".join(r.code for r in protein if r.code in RESIDUE_MASS and r.index not in bonded)
    summary: dict = {}
    if seq:
        mass = sum(RESIDUE_MASS[c] for c in seq) + WATER * n_chains_protein
        summary = {
            "mass_kda": round(mass / 1000, 2),
            "pI": round(brentq(lambda ph: net_charge(titratable, ph), 0, 14), 2),
            "charge_7_4": round(net_charge(titratable, 7.4), 2),
            "gravy": round(float(np.mean([KYTE_DOOLITTLE[c] for c in seq])), 2),
            "rg_mean": round(
                float(md.compute_rg(traj.atom_slice(top.select("protein"))).mean() * NM_TO_A), 2
            ),
            "rama_outliers_pct": round(_phi_outliers(frame0), 1),
            "pka_set": PKA_SET_NAME,
        }

    residues = [
        {
            "index": i,
            "resid": r.resSeq,
            "name": r.name,
            "code": r.code or "X",
            "chain": r.chain.index,
            "type": _kind(r),
        }
        for i, r in enumerate(keep)
    ]
    ptms = {}
    for r in keep:
        if r.name.upper() in PTM:
            full, mod = PTM[r.name.upper()]
            ptms.setdefault(
                r.name.upper(), {"code": r.name.upper(), "name": full, "modification": mod, "count": 0}
            )
            ptms[r.name.upper()]["count"] += 1

    # Secondary structure of frame 0 with the same DSSP as the Analysis tab.
    ss = None
    if protein:
        d = dssp(pdb_path, dcd_path, stride=max(1, traj.n_frames))
        letters = "".join(c[0] for c in d["codes"])
        ss = {"sequence": seq, "dssp": letters, "counts": {k: letters.count(k) for k in "HEC"}}

    site = None
    lig_atoms = top.select(f"resname {ligand}") if ligand else np.array([])
    if lig_atoms.size:
        near = md.compute_neighbors(frame0, 0.45, lig_atoms)[0]
        res = sorted(
            {top.atom(i).residue for i in near if _kind(top.atom(i).residue) != "ligand"},
            key=lambda r: r.index,
        )
        site = [f"{r.name}{r.resSeq}" for r in res if r.name.upper() not in SOLVENT]

    return {
        "n_frames": traj.n_frames,
        "n_chains": len(chains),
        "kind": "protein" if protein else ("nucleic" if any(r.is_nucleic for r in keep) else "other"),
        "summary": summary,
        "residues": residues,
        "ptms": list(ptms.values()),
        "secondary": ss,
        "disulfides": disulfides,
        "binding_site": site,
    }


def _propka(frame: md.Trajectory) -> dict[tuple[str, int], float]:
    """pKa of each titratable residue in one frame, from PROPKA.

    Keys are (residue type, residue number). Only the protein is passed to
    PROPKA, and propka is imported here so the server starts without it.
    """
    import propka.run

    fd, path = tempfile.mkstemp(suffix=".pdb")
    os.close(fd)
    try:
        frame.atom_slice(frame.topology.select("protein")).save(path)
        mol = propka.run.single(path, optargs=["--quiet"], write_pka=False)
    finally:
        os.unlink(path)
    out = {}
    for g in mol.conformations["AVR"].groups:
        # 99.99 marks a cysteine in a disulfide (not titratable); termini are left out.
        if g.residue_type in ACIDS | BASES and g.residue_type not in ("N+", "C-") and g.pka_value < 99:
            out[(g.residue_type, g.atom.res_num)] = round(float(g.pka_value), 2)
    return out


def _state(res: str, pka: float, ph: float) -> str:
    """Charge state of an acid or base at this pH from its pKa."""
    if res in ACIDS:
        return "Negative" if pka < ph else "Neutral"
    return "Positive" if pka > ph else "Neutral"


def protonation(pdb_path: str, dcd_path: str | None, ph: float = 7.2) -> dict:
    """Predicted pKa and charge state per titratable residue, first frame against last.

    Without a trajectory the PDB is used for both, so nothing changes.
    """
    ref = md.load(pdb_path)
    traj = md.load(dcd_path, top=ref) if dcd_path else ref
    first, last = _propka(traj[0]), _propka(traj[-1])
    rows = []
    for key in sorted(first, key=lambda k: k[1]):
        a, b = first[key], last.get(key, first[key])
        sa, sb = _state(key[0], a, ph), _state(key[0], b, ph)
        rows.append({"resid": key[1], "residue": key[0], "pka_first": a, "pka_last": b,
                     "state_first": sa, "state_last": sb, "changes": sa != sb})  # fmt: skip
    return {"ph": ph, "n_frames": traj.n_frames, "source": "DCD" if dcd_path else "PDB", "rows": rows}


PKA_TRAJ_TYPES = ("ASP", "GLU", "HIS", "LYS", "CYS", "TYR")


def pka_trajectory(pdb_path: str, dcd_path: str | None, *, stride: int = 1, ph: float = 7.2) -> dict:
    """PROPKA pKa of every titratable residue in every kept frame.
    HIS covers HID/HIE/HIP too (MDTraj loads them all as HIS)."""
    ref = md.load(pdb_path)
    traj = md.load(dcd_path, top=ref, stride=max(1, stride)) if dcd_path else ref
    per_frame = [_propka(traj[i]) for i in range(traj.n_frames)]
    keys = sorted({k for f in per_frame for k in f if k[0] in PKA_TRAJ_TYPES}, key=lambda k: k[1])
    return {
        "ph": ph,
        "frames": [i * max(1, stride) for i in range(traj.n_frames)],
        "residues": [f"{name}{num}" for name, num in keys],
        "pka": [[f.get(k) for f in per_frame] for k in keys],
    }
