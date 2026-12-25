from itertools import combinations

import numpy as np
import pytest
from ase import Atoms

import calm
from calm.slab.oriented._layer_partition import (
    LayerPartitionError, certify_equivalent_partitions, periodic_layer_partitions,
)


def _exhaustive(heights, period, tolerance):
    """Tiny independent subset oracle over distinct heights and true cyclic gaps."""
    sort = np.argsort(heights)
    z = heights[sort]
    gaps = np.diff(np.r_[z, z[0] + period])
    slack = 1e-10
    for count in range(1, len(z) + 1):
        candidates = []
        for edges in combinations(np.flatnonzero(gaps > slack), count):
            groups = [
                tuple(int(sort[i % len(z)]) for i in range(left + 1, right + 1))
                for left, right in zip((edges[-1] - len(z), *edges[:-1]), edges, strict=True)
            ]
            if all(sum(gaps[i % len(z)] for i in range(left + 1, right)) <= tolerance + slack
                   for left, right in zip((edges[-1] - len(z), *edges[:-1]), edges, strict=True)):
                candidates.append((sorted(gaps[list(edges)], reverse=True), _key(groups)))
        if candidates:
            for rank in range(count):
                maximum = max(score[rank] for score, _ in candidates)
                candidates = [(score, key) for score, key in candidates if maximum - score[rank] <= slack]
            return {key for _, key in candidates}
    raise AssertionError("oracle found no partition")


def _key(partition):
    return tuple(sorted(tuple(sorted(group)) for group in partition))


def test_cyclic_partition_matches_seeded_exhaustive_search():
    rng = np.random.default_rng(741)
    for _ in range(180):
        period = rng.choice([0.75, 1.5, 6])
        z = rng.integers(0, round(period * 100), size=rng.integers(1, 9)) / 100
        for sign in (1, -1):
            moved = (sign * z + rng.uniform(-period, period)) % period
            got = periodic_layer_partitions(moved / period, period_A=period, tolerance_A=0.3)
            assert {_key(groups) for groups in got} == _exhaustive(moved, period, 0.3)


def test_large_partition_fast_path_and_bounded_unresolved_cycle():
    phases = np.arange(6000) / 6000
    separated, = periodic_layer_partitions(phases, period_A=6000, tolerance_A=0.3)
    assert len(separated) == len(phases) and all(len(group) == 1 for group in separated)
    with pytest.raises(LayerPartitionError, match="exhausted its work bound"):
        periodic_layer_partitions(phases, period_A=6, tolerance_A=0.3)
    # Even with many compulsory boundaries, independent equal choices
    # inside each short chain make the number of minimum paths exponential.
    chains = (np.arange(16)[:, None] + [0, .2, .4]).ravel()
    with pytest.raises(LayerPartitionError, match="exhausted its work bound"):
        periodic_layer_partitions(chains / 16, period_A=16, tolerance_A=0.3)
    # Many sites at each height do not increase the path count. They still
    # consume space when expanding the finalists for the symmetry certificate.
    decorated = (np.arange(10)[:, None] + [0, .2, .4]).ravel()
    with pytest.raises(LayerPartitionError, match="exhausted its work bound"):
        periodic_layer_partitions(np.repeat(decorated / 10, 120), period_A=10, tolerance_A=0.3)


def _bulk(z, *, origin=0.0):
    atoms = Atoms(
        ["Cu", "Ni", "Ag", "Au", "Pd"][:len(z)],
        positions=np.c_[[.4, 1.28, 2.44, .92, 3.12][:len(z)],
                        [.6, 1.45, 3.35, 4.05, 2.25][:len(z)], z],
        cell=[4, 5, 6], pbc=True,
    )
    atoms.translate([0, 0, origin])
    atoms.wrap()
    return atoms


def _cuts(atoms, sign):
    return calm.generate_surfaces(atoms, miller=(0, 0, sign), layers=1, vacuum=4)


def _cut_key(surface):
    slab = surface.to_ase()
    return tuple(slab.symbols[np.argsort(slab.positions[:, 2])])


@pytest.mark.parametrize("sign", [1, -1])
def test_close_plane_chain_keeps_three_physical_cuts_and_both_faces(sign):
    z = [.1, .3, .5, .7, 3.2]
    reference = {_cut_key(s): s for s in _cuts(_bulk(z), sign)}
    expected = {
        ("Ag", "Au", "Pd", "Cu", "Ni"): (0.2, "AgAu", "CuNi"),
        ("Pd", "Cu", "Ni", "Ag", "Au"): (2.5, "Pd", "AgAu"),
        ("Cu", "Ni", "Ag", "Au", "Pd"): (2.9, "CuNi", "Pd"),
    }
    if sign == -1:
        expected = {key[::-1]: (gap, top, bottom) for key, (gap, bottom, top) in expected.items()}
    assert reference.keys() == expected.keys()
    for offset in (-.2, -.75, -.10000000005, .43):
        surfaces = _cuts(_bulk(z, origin=offset)[[1, 4, 3, 0, 2]], sign)
        assert len(surfaces) == 3
        for s in surfaces:
            key = _cut_key(s)
            gap, bottom, top = expected[key]
            assert (s.termination_bottom, s.termination_top) == (bottom, top)
            assert 6 - s.thickness == pytest.approx(gap, abs=1e-9, rel=0)
            assert s.termination_pair_identity == reference[key].termination_pair_identity


@pytest.mark.parametrize(("spacing", "count"), [(0.299999, 2), (0.3, 2), (0.300001, 3)])
def test_inclusive_cartesian_layer_limit_at_seam(spacing, count):
    for shift in (0., -.75):
        surfaces = _cuts(_bulk([.6, .6 + spacing, 3.], origin=shift), 1)
        assert len(surfaces) == count


def test_mean_plane_cut_cannot_split_a_group():
    z = [.1, .105, .11, .39, .43, .435, .44, .72]
    source = Atoms(
        "CuNiAgAuPdRhPtIr",
        positions=np.column_stack((np.linspace(.21, 3.7, 8), np.linspace(.31, 4, 8)**.9, z)),
        cell=[4, 5, 6], pbc=True,
    )
    # The groups span .29 Å each and cannot borrow a site from each other.
    # The midpoint between means falls below Au, inside the lower group.
    assert .5 * (np.mean(z[:4]) + np.mean(z[4:])) < z[3]
    cuts = _cuts(source, 1)
    assert len(cuts) == 2
    short = max(cuts, key=lambda s: s.thickness)
    assert 6 - short.thickness == pytest.approx(.04, abs=1e-9, rel=0)
    assert _cut_key(short) == ("Pd", "Rh", "Pt", "Ir", "Cu", "Ni", "Ag", "Au")


@pytest.mark.parametrize("perturbation", [0., 6e-12])
def test_centroid_cut_stays_clear_of_lower_plane_by_seam_tolerance(perturbation):
    heights = [.1, .1, .1, .4, .55, .55, .55, .85 + perturbation]
    source = Atoms(
        "CuNiAgAuPdRhPtIr",
        positions=np.column_stack((np.linspace(.21, 3.7, 8), np.linspace(.31, 4, 8)**.9, heights)),
        cell=[4, 5, 6], pbc=True,
    )
    inside, = [s for s in _cuts(source, 1) if s.thickness == pytest.approx(5.85, abs=1e-9)]
    slab = inside.to_ase()
    top_z = slab.positions[list(slab.symbols).index("Au"), 2]
    bottom_z = slab.positions[list(slab.symbols).index("Pd"), 2]
    assert top_z == pytest.approx(max(slab.positions[:, 2]), abs=1e-9)
    assert bottom_z == pytest.approx(min(slab.positions[:, 2]), abs=1e-9)


def test_screw_symmetry_certifies_both_ordered_faces_of_equivalent_partitions():
    start = np.array([[.19, .23], [.26, .31]])
    turn = np.array([[0, -1], [1, 0]])
    frac = np.array([
        [*site, step / 4]
        for step in range(4)
        for site in start @ np.linalg.matrix_power(turn, step).T
    ])
    source = Atoms("CuNi" * 4, scaled_positions=frac, cell=[4, 4, 1], pbc=True)
    for sign in (1, -1):
        reference = _cuts(source, sign).one()
        for offset in (-.125, -.25):
            moved = source[[7, 2, 3, 1, 4, 0, 6, 5]]
            moved.translate([0, 0, offset])
            moved.wrap()
            surface = _cuts(moved, sign).one()
            assert surface.termination_top == surface.termination_bottom == "Cu₂Ni₂"
            assert surface.termination_pair_identity == reference.termination_pair_identity
            assert surface.n_atoms == 8
            assert surface.thickness == pytest.approx(.75, abs=1e-9, rel=0)
            # Unlike-site distances within each physical plane survive the
            # screw rotation and match the independently known motif.
            atoms = surface.to_ase()
            for indices in np.argsort(atoms.positions[:, 2]).reshape(4, 2):
                a, b = indices
                assert set(atoms.symbols[indices]) == {"Cu", "Ni"}
                assert atoms.get_distance(a, b, mic=True) == pytest.approx(
                    4 * np.linalg.norm(start[1] - start[0]), abs=1e-9, rel=0
                )
    source.positions[3, 0] += .02
    material = calm.Material.from_ase(source)
    transform = np.asarray(material.standardization["transformation_matrix_input_from_standardized"])
    signed_normal = np.linalg.solve(transform.T, [0, 0, 1])
    np.testing.assert_allclose(signed_normal, np.rint(signed_normal), atol=1e-12, rtol=0)
    hkl = tuple(map(int, np.rint(signed_normal)))
    with pytest.raises(calm.UnsupportedOperationError, match="Ambiguous termination layers"):
        calm.generate_surfaces(material, miller=hkl, layers=1)


def test_one_group_tie_checks_which_planes_face_the_cleavage():
    cell = np.diag([4, 5, .5])
    phases = np.array([0., .5, 0.])
    positions = np.array([[.13, .43, 0], [.98, 1.43, .25], [2.48, 3.33, 0]])
    partitions = periodic_layer_partitions(phases, period_A=.5, tolerance_A=.3)
    assert len(partitions) == 2 and all(len(groups) == 1 for groups in partitions)
    assert not certify_equivalent_partitions(
        partitions, cell=cell, positions=positions, symbols=["Cu", "Ni", "Ag"],
        normal=np.array([0., 0., 1.]), operations=[np.eye(2, dtype=int)],
    )
    source = Atoms("CuNiAg", positions=positions, cell=cell, pbc=True)
    for origin in (0., .125):
        shifted = source.copy()
        shifted.translate([0, 0, origin])
        material = calm.Material.from_ase(shifted)
        transform = np.asarray(material.standardization["transformation_matrix_input_from_standardized"])
        hkl = tuple(map(int, np.rint(np.linalg.solve(transform.T, [0, 0, 1]))))
        with pytest.raises(calm.UnsupportedOperationError, match="ordered decorated faces"):
            calm.generate_surfaces(material, miller=hkl, layers=1)
    translation_partitions = periodic_layer_partitions(phases[:2], period_A=.5, tolerance_A=.3)
    assert certify_equivalent_partitions(
        translation_partitions, cell=cell, positions=np.array([[0., 0., 0.], [0., 0., .25]]),
        symbols=["Cu", "Cu"], normal=np.array([0., 0., 1.]), operations=[np.eye(2, dtype=int)],
    )


def test_ambiguous_layer_partition_is_failed_and_never_saved(tmp_path, monkeypatch):
    ambiguous = _bulk([.1, .3, .5, 3.2])
    ordinary = Atoms("Cu", cell=[4, 5, 6], pbc=True)
    x, z = (1, 0, 0), (0, 0, 1)
    settings = calm.SearchSettings(max_supercell_index=1, max_principal_strain=.02)
    for move in (0., -.2):
        source = ambiguous.copy()
        source.translate([0, 0, move])
        source.wrap()
        with pytest.raises(calm.UnsupportedOperationError, match="Ambiguous termination layers.*0.3 Å"):
            _cuts(source, 1)
    pairs = [(x, x), (z, x)]
    direct = calm.search_orientations(ambiguous, ordinary, pairs=pairs, layers=1,
                                      settings=settings, shifts_a={x: 0})
    assert direct.to_rows()[1]["status"] == "failed"
    assert direct.to_rows()[1]["n_retained"] is None
    with pytest.raises(calm.UnsupportedOperationError, match="failed"):
        direct.candidates()
    with calm.open_project(tmp_path / "project.calm") as project:
        study = project.orientations("cut", ambiguous, ordinary, layers=1, settings=settings)
        first = study.extend(pairs, shifts_a={x: 0})
        assert first.to_rows()[1]["status"] == "failed"
        assert project.names() == (study.search_name((x, x)),)
    with calm.open_project(tmp_path / "project.calm") as project:
        study = project.orientations("cut")
        from calm.slab import surface as surface_module

        generate = surface_module._build_terminations

        def reject_saved_cut(bulk, hkl, *args, **kwargs):
            assert hkl != x, "A saved study surface was regenerated"
            return generate(bulk, hkl, *args, **kwargs)

        monkeypatch.setattr(surface_module, "_build_terminations", reject_saved_cut)
        second = study.extend(pairs)
        assert second.reused_pairs == ((x, x),)
        assert second.to_rows()[1]["status"] == "failed"
        assert project.names() == (study.search_name((x, x)),)
        assert study.compare([(x, x)]).names == (study.search_name((x, x)),)
