"""Shared fixtures."""

import mdtraj as md
import numpy as np
import pytest


@pytest.fixture(scope="session")
def ion_box(tmp_path_factory):
    """A small periodic box of TIP3P-like waters on a 3.1 Å lattice with 8 CLA ions,
    5 jittered frames. The bundled trypsin example has no solvent, so the ion and
    water tools are tested on this instead."""
    rng = np.random.default_rng(0)
    top = md.Topology()
    chain = top.add_chain()
    n, a = 8, 0.31  # lattice points per side, spacing (nm)
    sites = [np.array([i, j, k]) * a for i in range(n) for j in range(n) for k in range(n)]
    ion_sites = set(rng.choice(len(sites), 8, replace=False).tolist())
    xyz = []
    for s_i, p in enumerate(sites):
        if s_i in ion_sites:
            r = top.add_residue("CLA", chain)
            top.add_atom("CLA", md.element.chlorine, r)
            xyz.append(p)
        else:
            r = top.add_residue("HOH", chain)
            o = top.add_atom("O", md.element.oxygen, r)
            h1 = top.add_atom("H1", md.element.hydrogen, r)
            h2 = top.add_atom("H2", md.element.hydrogen, r)
            top.add_bond(o, h1)
            top.add_bond(o, h2)
            xyz += [p, p + [0.0957, 0, 0], p + [-0.024, 0.0927, 0]]
    xyz = np.array(xyz)
    frames = np.stack([xyz + rng.normal(0, 0.01, xyz.shape) for _ in range(5)])
    box = np.full((5, 3), n * a)
    traj = md.Trajectory(frames, top, unitcell_lengths=box, unitcell_angles=np.full((5, 3), 90.0))
    d = tmp_path_factory.mktemp("ionbox")
    traj[0].save_pdb(str(d / "box.pdb"))
    traj.save_dcd(str(d / "box.dcd"))
    return str(d / "box.pdb"), str(d / "box.dcd")
