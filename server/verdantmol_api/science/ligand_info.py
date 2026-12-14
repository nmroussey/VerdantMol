"""Ligand page: identifiers, 2D drawings, properties and drug-likeness, all
from RDKit on the ligand's frame-0 coordinates (bond orders perceived)."""

from __future__ import annotations

import os
import sys

import mdtraj as md
import numpy as np
from rdkit import Chem, RDConfig
from rdkit.Chem import QED, Crippen, Descriptors, Lipinski, rdDetermineBonds
from rdkit.Chem import rdMolDescriptors as rdesc
from rdkit.Chem.Draw import rdMolDraw2D
from rdkit.Chem.FilterCatalog import FilterCatalog, FilterCatalogParams
from rdkit.Chem.Scaffolds import MurckoScaffold

sys.path.append(os.path.join(RDConfig.RDContribDir, "SA_Score"))
import sascorer  # noqa: E402  (RDKit Contrib module, found via the path above)

NM_TO_A = 10.0


def ligand_mol(pdb_path: str, resname: str, charge: int | None = None) -> tuple[Chem.Mol, int]:
    """Frame-0 ligand as an RDKit molecule; bond orders need the net charge,
    taken from `charge` or found by trying 0, +1, -1, +2, -2."""
    t = md.load(pdb_path)
    atoms = [a.index for a in t.topology.atoms if a.residue.name == resname]
    if not atoms:
        raise ValueError(f"No ligand residue named '{resname}'.")
    lines = [
        f"{t.topology.atom(i).element.symbol} {x:.4f} {y:.4f} {z:.4f}"
        for i, (x, y, z) in zip(atoms, t.xyz[0, atoms] * NM_TO_A, strict=True)
    ]
    block = f"{len(lines)}\n\n" + "\n".join(lines)
    for q in [charge] if charge is not None else [0, 1, -1, 2, -2]:
        mol = Chem.MolFromXYZBlock(block)
        try:
            rdDetermineBonds.DetermineBonds(mol, charge=q)
        except Exception:  # RDKit raises ValueError/RuntimeError when no bond ordering fits
            continue
        return mol, q
    raise ValueError("Bond orders could not be perceived; set the net charge.")


def svg(mol: Chem.Mol | None, size: int = 320) -> str | None:
    """2D drawing of a molecule as SVG text in the dark theme, or None for no molecule."""
    if mol is None or mol.GetNumAtoms() == 0:
        return None
    drawer = rdMolDraw2D.MolDraw2DSVG(size, size)
    opts = drawer.drawOptions()
    # Light colours for the dark theme: C grey-white, N sky blue, O coral, S gold.
    dark_theme(opts)
    rdMolDraw2D.PrepareAndDrawMolecule(drawer, Chem.Mol(mol))
    drawer.FinishDrawing()
    return drawer.GetDrawingText()


def murcko_scaffold(mol: Chem.Mol) -> Chem.Mol:
    """Bemis–Murcko scaffold: ring systems plus the linkers between them.
    Strips terminal non-ring atoms until none are left (written here because
    Chem.MurckoDecompose fails in this RDKit build)."""
    rw = Chem.RWMol(mol)
    while True:
        tips = [a.GetIdx() for a in rw.GetAtoms() if not a.IsInRing() and a.GetDegree() <= 1]
        if not tips or len(tips) == rw.GetNumAtoms():
            break
        for idx in sorted(tips, reverse=True):
            rw.RemoveAtom(idx)
    out = rw.GetMol()
    if not any(a.IsInRing() for a in out.GetAtoms()):
        return Chem.Mol()
    Chem.SanitizeMol(out)
    return out


def esol_logs(mol: Chem.Mol) -> float:
    """ESOL solubility estimate: logS = 0.16 - 0.63 cLogP - 0.0062 MW + 0.066 RB - 0.74 AP."""
    aromatic = sum(a.GetIsAromatic() for a in mol.GetAtoms()) / max(1, mol.GetNumHeavyAtoms())
    return (
        0.16
        - 0.63 * Crippen.MolLogP(mol)
        - 0.0062 * Descriptors.MolWt(mol)
        + 0.066 * Lipinski.NumRotatableBonds(mol)
        - 0.74 * aromatic
    )


def _catalog_hits(mol: Chem.Mol, which) -> list[str]:
    """Descriptions of the RDKit filter-catalog alerts (e.g. PAINS) the molecule matches."""
    params = FilterCatalogParams()
    params.AddCatalog(which)
    return [e.GetDescription() for e in FilterCatalog(params).GetMatches(mol)]


def ligand_report(pdb_path: str, resname: str, charge: int | None = None) -> dict:
    """Ligand page report: identifiers, drawings, properties and rule checks.

    The ligand is read from the PDB with the given (or guessed) charge.
    Descriptors are computed on a clean 2D copy rebuilt from SMILES. The
    report also covers Lipinski's rule of five and PAINS and Brenk alerts.
    """
    mol3d, q = ligand_mol(pdb_path, resname, charge)
    Chem.SanitizeMol(mol3d)
    # A clean 2D copy (via SMILES) for descriptors and drawings.
    mol = Chem.MolFromSmiles(Chem.MolToSmiles(Chem.RemoveHs(mol3d)))
    mw, logp, tpsa = Descriptors.MolWt(mol), Crippen.MolLogP(mol), rdesc.CalcTPSA(mol)
    hbd, hba, rb = Lipinski.NumHDonors(mol), Lipinski.NumHAcceptors(mol), Lipinski.NumRotatableBonds(mol)
    mr, n_atoms = Crippen.MolMR(mol), mol3d.GetNumAtoms()
    scaffold = murcko_scaffold(mol)
    framework = MurckoScaffold.MakeScaffoldGeneric(scaffold) if scaffold.GetNumAtoms() else None
    ro5 = [
        {"rule": "MW ≤ 500", "value": round(mw, 2), "pass": mw <= 500},
        {"rule": "LogP ≤ 5", "value": round(logp, 2), "pass": logp <= 5},
        {"rule": "HBD ≤ 5", "value": hbd, "pass": hbd <= 5},
        {"rule": "HBA ≤ 10", "value": hba, "pass": hba <= 10},
    ]
    pains = _catalog_hits(mol, FilterCatalogParams.FilterCatalogs.PAINS)
    brenk = _catalog_hits(mol, FilterCatalogParams.FilterCatalogs.BRENK)
    return {
        "resname": resname,
        "charge_used": q,
        "smiles": Chem.MolToSmiles(mol),
        "inchikey": Chem.MolToInchiKey(mol),
        "svg": svg(mol),
        "framework_svg": svg(framework),
        "scaffold_svg": svg(scaffold),
        "properties": {
            "MW": round(mw, 2),
            "Heavy atoms": mol.GetNumHeavyAtoms(),
            "Formal charge": Chem.GetFormalCharge(mol),
            "LogP": round(logp, 2),
            "TPSA": round(tpsa, 1),
            "HBD": hbd,
            "HBA": hba,
            "Fsp3": round(rdesc.CalcFractionCSP3(mol), 2),
            "Rotatable bonds": rb,
            "Aromatic rings": rdesc.CalcNumAromaticRings(mol),
            "Stereocentres": len(Chem.FindMolChiralCenters(mol, includeUnassigned=True)),
            "Molar refractivity": round(mr, 2),
            "LogS (ESOL)": round(esol_logs(mol), 2),
            "QED": round(QED.qed(mol), 3),
            "SA score": round(sascorer.calculateScore(mol), 1),
        },
        "ro5": ro5,
        "ro5_violations": sum(not r["pass"] for r in ro5),
        "filters": [
            {
                "name": "Veber",
                "criteria": "RB ≤ 10 and TPSA ≤ 140",
                "pass": rb <= 10 and tpsa <= 140,
                "hits": [],
            },
            {
                "name": "Ghose",
                "criteria": "MW 160–480, LogP −0.4–5.6, MR 40–130, atoms 20–70",
                "pass": 160 <= mw <= 480 and -0.4 <= logp <= 5.6 and 40 <= mr <= 130 and 20 <= n_atoms <= 70,
                "hits": [],
            },
            {"name": "PAINS", "criteria": "no PAINS substructure", "pass": not pains, "hits": pains},
            {"name": "Brenk", "criteria": "no Brenk structural alert", "pass": not brenk, "hits": brenk},
        ],
    }


def ligand_rmsd_vs_structure(pdb_path: str, dcd_path: str, resname: str, stride: int = 1) -> dict:
    """Ligand heavy-atom RMSD (Å) to the loaded PDB after a backbone fit;
    no refit on the ligand and no symmetry correction."""
    ref = md.load(pdb_path)
    from verdantmol_api.science.stability import image_near_macro

    traj = image_near_macro(md.load(dcd_path, top=ref, stride=max(1, stride)))
    top = ref.topology
    backbone = top.select("backbone") if top.select("backbone").size else top.select("name P")
    heavy = top.select(f"resname {resname} and not element H")
    if heavy.size == 0:
        raise ValueError(f"No heavy atoms in ligand '{resname}'.")
    traj.superpose(ref, 0, atom_indices=backbone)
    diff = traj.xyz[:, heavy] - ref.xyz[0, heavy]
    values = np.sqrt((diff**2).sum(-1).mean(-1)) * NM_TO_A
    return {
        "frames": [int(i * max(1, stride)) for i in range(traj.n_frames)],
        "rmsd": [round(float(v), 4) for v in values],
        "stats": {"min": float(values.min()), "max": float(values.max()), "mean": float(values.mean())},
    }


LIGHT = (0.87, 0.87, 0.89)
DARK_PALETTE = {
    1: (0.75, 0.75, 0.78),
    6: LIGHT,
    7: (0.45, 0.7, 1.0),
    8: (1.0, 0.45, 0.4),
    16: (0.95, 0.8, 0.3),
}


def dark_theme(opts) -> None:
    """Light atoms, labels and notes for drawing on VerdantMol's dark background."""
    opts.clearBackground = False
    opts.setBackgroundColour((0, 0, 0, 0))
    opts.updateAtomPalette(DARK_PALETTE)
    opts.setAnnotationColour((0.85, 0.85, 0.6, 1.0))
    opts.setAtomNoteColour((0.85, 0.85, 0.6, 1.0))
    opts.setLegendColour(LIGHT + (1.0,))


def picker_drawing(pdb_path: str, resname: str, size: int = 400) -> dict | None:
    """2D drawing of every ligand atom (hydrogens included), labelled with its PDB
    name, plus each atom's pixel position so the web page can make it clickable."""
    try:
        mol, _ = ligand_mol(pdb_path, resname)
        Chem.SanitizeMol(mol)
    except Exception:  # no ligand, or bond orders not perceivable: chips still work
        return None
    top = md.load_topology(pdb_path)
    atoms = [a for a in top.atoms if a.residue.name == resname]
    if mol.GetNumAtoms() != len(atoms):
        return None
    from rdkit.Chem import rdDepictor

    mol = Chem.Mol(mol)  # ligand_mol keeps topology order, hydrogens as explicit atoms
    mol.RemoveAllConformers()
    rdDepictor.Compute2DCoords(mol)
    for rd_atom, top_atom in zip(mol.GetAtoms(), atoms, strict=True):
        rd_atom.SetProp("atomNote", top_atom.name)
    drawer = rdMolDraw2D.MolDraw2DSVG(size, size)
    opts = drawer.drawOptions()
    dark_theme(opts)
    opts.annotationFontScale = 0.55
    drawer.DrawMolecule(mol)
    drawer.FinishDrawing()
    coords = []
    for i, top_atom in enumerate(atoms):
        p = drawer.GetDrawCoords(i)
        coords.append({"index": top_atom.index, "x": round(p.x, 1), "y": round(p.y, 1)})
    return {"svg": drawer.GetDrawingText(), "size": size, "atoms": coords}


def ligand_pka(pdb_path: str, resname: str, charge: int | None = None) -> dict:
    """Microstate pKa values from pkasolver (graph neural network, optional
    'pka' extra). Each value belongs to one atom, the reaction centre."""
    import contextlib
    import io

    try:
        from pkasolver.query import calculate_microstate_pka_values
    except ImportError as e:
        raise ValueError(
            "pkasolver is not installed: run scripts/fetch_pkasolver.sh, then uv sync --extra pka."
        ) from e
    mol3d, _ = ligand_mol(pdb_path, resname, charge)
    Chem.SanitizeMol(mol3d)
    mol = Chem.MolFromSmiles(Chem.MolToSmiles(Chem.RemoveHs(mol3d)))
    # pkasolver's bundled Dimorphite-DL parses sys.argv, so hide the host's arguments,
    # and it prints progress and citations, so silence stdout.
    argv, sys.argv = sys.argv, sys.argv[:1]
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            states = calculate_microstate_pka_values(mol)
    finally:
        sys.argv = argv
    sites = []
    for s in states:
        atom = mol.GetAtomWithIdx(int(s.reaction_center_idx))
        sites.append(
            {"pka": round(float(s.pka), 2), "atom_index": atom.GetIdx(), "element": atom.GetSymbol()}
        )
    note = None
    if not sites:
        note = "pkasolver found no ionisable site (known limit: amidines such as benzamidine get no pKa)."
    highlight = svg_highlight(mol, [x["atom_index"] for x in sites])
    return {"smiles": Chem.MolToSmiles(mol), "sites": sites, "note": note, "svg": highlight}


def svg_highlight(mol: Chem.Mol, atoms: list[int], size: int = 320) -> str:
    """2D drawing with the given atoms highlighted and labelled 'site 1', 'site 2', ..."""
    drawer = rdMolDraw2D.MolDraw2DSVG(size, size)
    opts = drawer.drawOptions()
    dark_theme(opts)
    m = Chem.Mol(mol)
    for i in atoms:
        m.GetAtomWithIdx(i).SetProp("atomNote", f"site {atoms.index(i) + 1}")
    rdMolDraw2D.PrepareAndDrawMolecule(
        drawer, m, highlightAtoms=atoms, highlightAtomColors={i: (0.13, 0.55, 0.13) for i in atoms}
    )
    drawer.FinishDrawing()
    return drawer.GetDrawingText()
