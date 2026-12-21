"""Independent controls for stacking phase, atom span and both contacts."""

from pathlib import Path

import numpy as np
import pytest
from ase.build import bulk

import calm
from calm.slab.oriented._thickness import SlabThicknessLimitError


def _check_fcc_translations(delta, a):
    # In units of a/2 the FCC translation lattice has even coordinate sum.
    half = delta * (2 / a)
    np.testing.assert_allclose(half, np.rint(half), rtol=0, atol=1e-10)
    assert np.all(np.rint(half).astype(int).sum(axis=1) % 2 == 0)


def _cubic_frame(surface, h, primitive_volume, step):
    rotation = np.asarray(surface.transforms["R_conv_to_slab"])
    np.testing.assert_allclose(rotation[2], h / np.linalg.norm(h), atol=1e-12, rtol=0)
    np.testing.assert_allclose(rotation.T @ rotation, np.eye(3), atol=1e-12, rtol=0)
    assert np.linalg.det(rotation) == pytest.approx(1, abs=1e-12)
    assert surface.area == pytest.approx(primitive_volume / step, abs=1e-10)
    return rotation


@pytest.mark.parametrize("steps", [1, 4])
@pytest.mark.parametrize("cubic", [True, False], ids=["conventional", "primitive"])
@pytest.mark.parametrize("metal,lattice,a", [("Cu", "fcc", 3.61), ("W", "bcc", 3.16)])
@pytest.mark.parametrize("hkl", [(1, 0, 0), (1, 1, 0), (-2, -2, -2), (4, -2, 0)])
def test_centered_cubic_steps_and_site_images(cubic, metal, lattice, a, hkl, steps):
    source = bulk(metal, lattice, a=a, cubic=cubic)
    surface = calm.generate_surfaces(source, miller=hkl, layers=steps, vacuum=0).one()
    slab = surface.to_ase()
    h = np.array(hkl) // np.gcd.reduce(hkl)
    # The centering translations insert a plane halfway through the
    # conventional spacing if their dot product with h is half-integral.
    if lattice == "fcc":
        half_step = not np.all(h % 2 == 1)
    else:
        half_step = h.sum() % 2 == 1
    step = a / np.linalg.norm(h) / (2 if half_step else 1)
    assert surface.miller == tuple(h)
    assert slab.get_chemical_symbols() == [metal] * steps
    np.testing.assert_allclose(
        np.sort(slab.positions[:, 2]),
        (np.arange(steps) + 0.5) * step,
        atol=1e-10,
        rtol=0,
    )
    assert surface.thickness == pytest.approx((steps - 1) * step, abs=1e-10)
    assert slab.cell[2, 2] == pytest.approx(steps * step, abs=1e-10)
    rotation = _cubic_frame(surface, h, a**3 / (4 if lattice == "fcc" else 2), step)
    delta = np.vstack([slab.cell[:2], slab.positions - slab.positions[0]]) @ rotation
    if lattice == "fcc":
        _check_fcc_translations(delta, a)
    else:
        # BCC translations in half-cell units have three equal parities.
        half = delta * (2 / a)
        np.testing.assert_allclose(half, np.rint(half), atol=1e-10, rtol=0)
        parity = np.rint(half).astype(int) % 2
        assert np.all(parity == parity[:, :1])


@pytest.mark.parametrize("origin", [(0, 0, 0), (0.2, 0.4, 0)])
@pytest.mark.parametrize("steps", [1, 3, 6])
def test_antifluorite_cuts_preserve_ordered_sites_and_span(origin, steps):
    source = calm.tutorial_structure("li2o")
    source.translate(origin)
    a = source.cell[0, 0]
    d = a / np.sqrt(3)
    # FCC O planes and tetrahedral Li planes at ±d/4. Cutting at the
    # three gap midpoints gives these heights in eighths of a repeat.
    motifs = {
        ("O", "Li"): (["Li", "Li", "O"], [1, 5, 7]),
        ("Li", "Li"): (["Li", "O", "Li"], [2, 4, 6]),
        ("Li", "O"): (["O", "Li", "Li"], [1, 3, 7]),
    }
    for surface in calm.generate_surfaces(
        source, miller=(1, 1, 1), layers=steps, vacuum=0
    ):
        symbols, eighths = motifs.pop(
            (surface.termination_top, surface.termination_bottom)
        )
        atoms = surface.to_ase()
        order = np.argsort(atoms.positions[:, 2])
        expected = (np.arange(steps)[:, None] + np.array(eighths) / 8).ravel() * d
        assert [atoms.symbols[i] for i in order] == symbols * steps
        np.testing.assert_allclose(
            atoms.positions[order, 2], expected, rtol=0, atol=1e-10
        )
        assert surface.thickness == pytest.approx(np.ptp(expected), abs=1e-10)

        oxygen = atoms.positions[atoms.numbers == 8]
        rotation = _cubic_frame(surface, np.ones(3), a**3 / 4, d)
        _check_fcc_translations(
            np.vstack([atoms.cell[:2], oxygen - oxygen[0]]) @ rotation, a
        )
        tetrahedral = (atoms.positions[atoms.numbers == 3] - oxygen[0]) @ rotation / a
        np.testing.assert_allclose(tetrahedral % 0.5, 0.25, rtol=0, atol=1e-10)
    assert not motifs


def _contacts(interface):
    atoms = interface.to_ase()
    sites = []
    for number, indices in (
        (29, interface.side_a_indices),
        (28, interface.side_b_indices),
    ):
        assert np.all(atoms.numbers[indices] == number)
        sites.append(indices[np.argsort(atoms.positions[indices, 2])])
    cu, ni = sites
    xy = atoms.get_scaled_positions(wrap=False)[:, :2]
    offsets = xy[ni[[0, -1]]] - xy[cu[[-1, 0]]]
    return offsets, sites


def _run_guide_example(heading):
    page = Path(__file__).resolve().parents[2] / "docs/use/surfaces.md"
    section = page.read_text(encoding="utf-8").split(f"## {heading}\n", 1)[1].split("\n## ", 1)[0]
    code = section.split("```python\n", 1)[1].split("\n```", 1)[0]
    namespace = {}
    exec(compile(code, str(page), "exec"), namespace)
    return namespace


def test_guide_previews_each_registered_oxide_cut(capsys):
    rows = _run_guide_example("Preview thickness before building")["rows"]
    assert capsys.readouterr().out.splitlines() == ["0 3 3 4", "1 4 6 4", "2 3 3 4"]
    assert rows[1]["exact"]["n_atoms"] == 18
    assert round(rows[1]["exact"]["thickness_A"], 3) == 14.778


def test_guide_series_preserves_maps_and_both_registries(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    series = _run_guide_example("Grow Cu without changing either contact")["series"]
    reference = series[0].candidate
    inplane = series[0].to_ase().cell.array[:2]
    for steps, model in zip((3, 6, 9), series, strict=True):
        match = model.candidate
        np.testing.assert_array_equal(match.supercell_a, reference.supercell_a)
        np.testing.assert_array_equal(match.supercell_b, reference.supercell_b)
        np.testing.assert_allclose(match.rotation_a, reference.rotation_a, atol=1e-12, rtol=0)
        np.testing.assert_allclose(match.rotation_b, reference.rotation_b, atol=1e-12, rtol=0)
        offsets, (cu, ni) = _contacts(model)
        assert (len(cu), len(ni)) == (steps, 3)
        # ABC stacking gives one third at the first contact and two
        # thirds at the second, both expressed as Ni minus Cu modulo 1.
        expected = [[1 / 3, 1 / 3], [2 / 3, 2 / 3]]
        np.testing.assert_allclose(offsets % 1, expected, atol=1e-10, rtol=0)
        atoms = model.to_ase()
        np.testing.assert_allclose(atoms.cell.array[:2], inplane, atol=1e-12, rtol=0)
        np.testing.assert_allclose(atoms.cell.array[2, :2], 0, atol=1e-12, rtol=0)
        z = atoms.positions[:, 2]
        gaps = [z[ni[0]] - z[cu[-1]], z[cu[0]] + atoms.cell[2, 2] - z[ni[-1]]]
        np.testing.assert_allclose(gaps, 2.4, atol=1e-10, rtol=0)
    assert capsys.readouterr().out.splitlines() == [
        "3 0 4.168 6", "6 0 10.421 9", "9 0 16.674 12",
    ]


def test_guide_rejected_request_explains_required_steps(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    _run_guide_example("Understand a rejected thickness request")
    message = capsys.readouterr().out
    assert "Shift 0 requires 11 steps" in message
    assert "max_n_layers=10" in message


def test_one_step_phase_error_changes_the_boundary_contact_at_fixed_first_contact():
    # One atom per (111) plane. Use the same determinant-one maps and
    # check the ABC advance of every site in this common fractional basis.
    def slabs(key, counts):
        source = calm.tutorial_structure(key)
        return {
            n: calm.generate_surfaces(
                source, miller=(1, 1, 1), layers=n, vacuum=0
            ).one()
            for n in counts
        }

    copper = slabs("cu", (3, 4, 6, 7))
    nickel = slabs("ni", (3, 4, 6))
    assert copper[3].termination_pair_identity == copper[4].termination_pair_identity
    assert copper[3].scientific_id != copper[4].scientific_id
    reference = None
    for na, nb in ((3, 3), (4, 3), (6, 3), (7, 3), (3, 4), (3, 6)):
        matches = calm.search_interfaces(
            copper[na],
            nickel[nb],
            max_supercell_index=1,
            max_principal_strain=0.05,
            max_atoms=30,
            surface_symmetry_mode="identity_only",
        )
        (match,) = [
            candidate for candidate in matches.candidates
            if candidate.supercell_a.tolist() == [[1, 1], [0, 1]]
            and candidate.supercell_b.tolist() == [[-1, 0], [-1, -1]]
        ]
        np.testing.assert_array_equal(match.supercell_a, [[1, 1], [0, 1]])
        np.testing.assert_array_equal(match.supercell_b, [[-1, 0], [-1, -1]])
        initial, _ = _contacts(match.build(alpha=0.5, gap=2.4))
        shift = (1 / 3 - initial[0]) % 1
        adjusted = match.build(alpha=0.5, gap=2.4, translation=tuple(shift))
        offsets, (cu, ni) = _contacts(adjusted)
        atoms = adjusted.to_ase()
        frame = np.stack([match.rotation_a, match.rotation_b, atoms.cell.array[:2, :2]])
        if reference is None:
            reference = frame
        np.testing.assert_allclose(frame, reference, rtol=0, atol=1e-12)
        assert (len(cu), len(ni)) == (na, nb)
        z = atoms.positions[:, 2]
        gaps = [z[ni[0]] - z[cu[-1]], z[cu[0]] + atoms.cell[2, 2] - z[ni[-1]]]
        np.testing.assert_allclose(gaps, 2.4, rtol=0, atol=1e-10)
        xy = atoms.get_scaled_positions(wrap=False)[:, :2]
        for sites, a in ((cu, 3.61), (ni, 3.52)):
            np.testing.assert_allclose(
                np.diff(z[sites]), a / np.sqrt(3), atol=1e-10, rtol=0
            )
            np.testing.assert_allclose(
                np.diff(xy[sites], axis=0) % 1, 1 / 3, atol=1e-10, rtol=0
            )
        # Add the two through-slab displacements to B-bottom minus A-top.
        # Allow quantization only on the chosen registry, modulo both axes.
        expected = np.array([1 / 3, (1 + (na - 1) + (nb - 1)) / 3])
        residual = offsets - expected[:, None]
        np.testing.assert_allclose(residual, np.rint(residual), atol=2e-8, rtol=0)


def test_current_minimum_span_and_step_cap_baseline():
    def sizes(key, target, hkl=(1, 1, 1)):
        return calm.generate_surfaces(
            calm.tutorial_structure(key), miller=hkl, thickness=target, vacuum=0
        )

    assert sizes("cu", 4.168).one().layers == 3
    assert sizes("ni", 4.168).one().layers == 4
    threshold = 2 * 3.61 / np.sqrt(3) + 1e-4
    assert sizes("cu", threshold - 1e-8).one().layers == 3
    assert sizes("cu", threshold + 1e-8).one().layers == 4
    cuts = sizes("li2o", 7.0)
    assert [
        (s.termination_shift, s.termination_top, s.termination_bottom, s.layers)
        for s in cuts
    ] == [(0, "O", "Li", 4), (1, "Li", "Li", 4), (2, "Li", "O", 4)]
    d = calm.tutorial_structure("li2o").cell[0, 0] / np.sqrt(3)
    np.testing.assert_allclose(
        [s.thickness for s in cuts], d * np.array([3.75, 3.5, 3.75]), rtol=0, atol=1e-10
    )
    with pytest.raises(SlabThicknessLimitError, match="max_n_layers=10"):
        sizes("cu", 7.5, (2, 1, 0))
    # The target-width cap does not restrict explicitly requested counts.
    for n in (10, 11, 20):
        surface = calm.generate_surfaces(
            calm.tutorial_structure("cu"), miller=(2, 1, 0), layers=n, vacuum=0
        ).one()
        assert surface.layers == n
        assert surface.generation["construction"]["parent_phase_steps"] == n % 10
        assert surface.thickness == pytest.approx(
            (n - 1) * 3.61 / (2 * np.sqrt(5)), abs=1e-10
        )
