"""Reproduction and semantic mutations for the private S04 artifact reader."""

from copy import deepcopy
from hashlib import sha256
import math
import os
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from finite_artifact import (
    FiniteArtifactError, SourceStatus, envelope, f64,
    read_artifact, verify_replay_source,
)
from pilot_bridge import (
    FIXTURES, _frame, exact_geo, from_self_pilot, from_unlike_pilot,
    self_fixture, unlike_fixture,
)


def unlike_nonzero():
    """Independent two-species analytic check, not a real materials benchmark."""
    alpha, scale = 0.3, 1.03
    common = 2 * scale**alpha
    lateral = 1.5
    registry = [0.25, 0.125]
    cell = [[common, 0.0, 0.0], [0.0, lateral, 0.0], [0.0, 0.0, 6.2]]
    pbc = [True, True, True]
    sides = []
    for i, (num, a, shift, z0, n) in enumerate((
        (11, 1.0, 0.0, 0.9, 2), (17, 2 * scale, 0.3, 1.1, 1),
    )):
        pos = [[0.25 * a, 0.4, z0], [0.75 * a, 0.5, z0 + 0.6]]
        lcell = [[a, 0.0, 0.0], [0.0, lateral, 0.0], [0.0, 0.0, 2.4]]
        finite = exact_geo({"numbers": [num, num], "pbc": pbc,
                            "positions_A": pos, "cell_rows_A": lcell})
        raw = deepcopy(finite)
        if shift:
            raw["cell_rows_A"][2][0] = f64(shift)
            raw["positions_A"][0][0] = f64(pos[0][0] + a)
        deform_x = (common / (n * a))
        sides.append({
            "source_sha256": sha256(bytes([num])).hexdigest(),
            "signed_frame": _frame([0, 0, 1], [[1, 0, 0], [0, 1, 0], [0, 0, 1]],
                                   basis="standardized_cartesian", basis_hkl=[0, 0, 1],
                                   basis_cell=[[1, 0, 0], [0, 1, 0], [0, 0, 1]]),
            "cut_phase": f64(0.5), "cut_gap_unwrapped": [f64(0.4), f64(0.6)], "repeat_count": 1, "raw_cut": raw,
            "finite_boundary": finite, "integer_map_col": [[n, 0], [0, 1]],
            "rotation": [[f64(1.0), f64(0.0)], [f64(0.0), f64(1.0)]],
            "deformation": [[f64(deform_x), f64(0.0)], [f64(0.0), f64(1.0)]],
            "witnesses": ([[0, 0, 0, 0], [1, 1, 0, 0], [2, 0, 1, 0], [3, 1, 1, 0]]
                          if not i else [[4, 0, 0, 0], [5, 1, 0, 0]]),
        })
    nodes = [[0.25*common/2, 0.4, 0.0], [0.75*common/2, 0.5, 0.6],
             [1.25*common/2, 0.4, 0.0], [1.75*common/2, 0.5, 0.6],
             [0.50*common, 0.4+registry[1]*lateral, 2.3],
             [0.00, 0.5+registry[1]*lateral, 2.9]]
    state = {"sides": sides, "interface": exact_geo({
        "numbers": [11] * 4 + [17] * 2, "positions_A": nodes, "cell_rows_A": cell, "pbc": pbc,
    }), "build_algorithm": "finite-affine-registry-v1", "match_key": [2, 0, 0, 1, 1, 0, 0, 1],
             "strain_cap": f64(0.04), "alpha": f64(alpha),
             "registry_frac": [f64(v) for v in registry], "gaps_A": [f64(1.7), f64(3.3)],
             "contacts": [
                {"before": "A.top", "after": "B.bottom", "image_z": 0,
                 "top_indices": [1, 3], "bottom_indices": [4], "gap_A": f64(1.7)},
                {"before": "B.top", "after": "A.bottom", "image_z": 1,
                 "top_indices": [5], "bottom_indices": [0, 2], "gap_A": f64(3.3)},
             ]}
    return state


class TestFiniteArtifact(unittest.TestCase):
    def setUp(self):
        self.dir = TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name) / "state.json"

    def read(self, payload):
        self.path.write_bytes(envelope(payload))
        return read_artifact(self.path)

    def test_real_pilot_round_trip_source_independent(self):
        old = self_fixture()
        result = self.read(from_self_pilot(old))
        self.assertEqual(result.canonical_artifact, self.path.read_bytes())
        self.assertEqual(result.geometry.atomic_numbers, tuple(old["interface"]["numbers"]))
        for key, actual in (("cell_rows_A", result.geometry.cell_rows_A),
                            ("positions_A", result.geometry.positions_A)):
            self.assertEqual([struct.pack("<ddd", *r) for r in actual],
                             [struct.pack("<ddd", *r) for r in old["interface"][key]])
        self.assertEqual(result.side_members[1], tuple(range(26, 52)))
        self.assertEqual([c.before for c in result.contacts], ["A.top", "B.top"])
        self.assertEqual([c.periodic_image_z for c in result.contacts], [0, 1])
        self.assertAlmostEqual(result.contacts[0].normal_gap_A, 1.7)
        self.assertAlmostEqual(result.contacts[1].normal_gap_A, 3.3)
        self.assertEqual([c.top_indices for c in result.contacts], [(5,), (31,)])
        # Fresh process has only NumPy/std-lib reader and the artifact.
        reopened = subprocess.run([sys.executable, "-c",
            "import sys; from finite_artifact import read_artifact; "
            "r=read_artifact(sys.argv[1]); assert not any(x in sys.modules "
            "for x in ('ase','spglib','calm','sqlalchemy')); print(r.fingerprint)",
            str(self.path)], check=True, capture_output=True, text=True)
        self.assertEqual(reopened.stdout.strip(), result.fingerprint)

    def test_real_albite_anorthite_from_frozen_artifact(self):
        old = unlike_fixture()
        encoded = envelope(from_unlike_pilot(old))
        fixture = FIXTURES / "albite-anorthite.finite-v1.json"
        self.assertEqual(encoded, fixture.read_bytes())
        result = read_artifact(fixture)
        self.assertEqual(result.canonical_artifact, encoded)
        self.assertEqual([len(m) for m in result.side_members], [52, 104])
        self.assertEqual(result.geometry.atomic_numbers, tuple(old["interface"]["numbers"]))
        for key, actual in (("cell_rows_A", result.geometry.cell_rows_A),
                            ("positions_A", result.geometry.positions_A)):
            self.assertEqual([struct.pack("<ddd", *r) for r in actual],
                             [struct.pack("<ddd", *r) for r in old["interface"][key]])
        self.assertAlmostEqual(result.signed_principal_strains[0][0], -0.01095461415)
        self.assertAlmostEqual(result.signed_principal_strains[1][1], 0.01095461415)
        source, assembly = old["source_B"], old["assembly"]
        for contact, expected in zip(result.contacts, assembly["ordered_contacts"], strict=True):
            self.assertEqual(contact.top_indices, tuple(expected["top_indices"]))
            self.assertEqual(contact.bottom_indices, tuple(expected["bottom_indices"]))
            self.assertAlmostEqual(contact.normal_gap_A, expected["normal_gap_A"])
        cif = Path(self.dir.name) / "anorthite.cif"
        cif.write_bytes(source["cif"].encode("utf-8"))
        self.assertEqual(verify_replay_source(result, "B", cif).status, SourceStatus.VERIFIED)
        self.assertEqual(verify_replay_source(result, "A", cif).status, SourceStatus.CHANGED)
        cif.unlink()
        self.assertEqual(verify_replay_source(result, "B", cif).status, SourceStatus.MISSING)
        reopened = subprocess.run([sys.executable, "-c",
            "import sys; from finite_artifact import read_artifact; "
            "r=read_artifact(sys.argv[1]); assert len(r.geometry.atomic_numbers)==156; "
            "assert not any(x in sys.modules for x in ('ase','spglib','calm','sqlalchemy')); "
            "print(r.fingerprint)",
            str(fixture)], check=True, capture_output=True, text=True)
        self.assertEqual(reopened.stdout.strip(), result.fingerprint)

    def test_replay_source_has_distinct_states(self):
        old = self_fixture()
        artifact = self.read(from_self_pilot(old))
        cif = Path(self.dir.name) / "selected.cif"
        self.assertEqual(verify_replay_source(artifact, "A", cif).status, SourceStatus.MISSING)
        cif.write_bytes(old["source"]["cif"].encode("utf-8"))
        verified = verify_replay_source(artifact, "A", cif)
        self.assertEqual(verified.status, SourceStatus.VERIFIED)
        cif.write_bytes(b"new")
        self.assertEqual(verify_replay_source(artifact, "A", cif).status, SourceStatus.CHANGED)
        self.assertEqual(sha256(verified.data).hexdigest(), old["source"]["cif_sha256"])
        self.assertEqual(artifact, read_artifact(self.path))
        self.assertEqual(verify_replay_source(artifact, "A", cif.parent).status, SourceStatus.UNREADABLE)
        with patch("finite_artifact.MAX_BYTES", 2):
            self.assertEqual(verify_replay_source(artifact, "A", cif).status, SourceStatus.TOO_LARGE)

    def test_nonzero_analytic_unlike_hencky_and_exact_supercell_witnesses(self):
        result = self.read(unlike_nonzero())
        e_a, e_b = result.signed_principal_strains
        self.assertAlmostEqual(e_a[1], 0.3 * math.log(1.03))
        self.assertAlmostEqual(e_b[0], -0.7 * math.log(1.03))
        self.assertEqual(result.side_members, ((0, 1, 2, 3), (4, 5)))
        self.assertEqual(result.contacts[0].top_indices, (1, 3))
        self.assertEqual(result.contacts[1].bottom_indices, (0, 2))
        self.assertNotEqual(result.source_sha256[0], result.source_sha256[1])

    def test_mutations_are_rejected_even_with_a_new_valid_hash(self):
        cases = {
            "top_index": lambda p: p["contacts"][0].update(top_indices=[1, 2]),
            "contact_image": lambda p: p["contacts"][1].update(image_z=0),
            "contact_gap": lambda p: p["contacts"][0].update(gap_A=f64(1.71)),
            "swap_sides": lambda p: p["sides"].reverse(),
            "wrong_atom": lambda p: p["interface"]["atomic_numbers"].__setitem__(0, 17),
            "wrong_coset": lambda p: p["sides"][0]["witnesses"][2].__setitem__(2, 0),
            "wrong_registry": lambda p: p["registry_frac"].__setitem__(0, f64(0.20)),
            "wrong_alpha": lambda p: p.update(alpha=f64(0.5)),
            "inadmissible": lambda p: p.update(strain_cap=f64(0.01)),
            "raw_changed": lambda p: p["sides"][1]["raw_cut"]["positions_A"][0].__setitem__(2, f64(1.4)),
            "boolean_integer": lambda p: p["sides"][0]["witnesses"][0].__setitem__(0, False),
            "zero_miller": lambda p: p["sides"][0]["signed_frame"].update(standardized_hkl_signed=[0, 0, 0]),
            "signed_normal": lambda p: p["sides"][0]["signed_frame"]["basis_hkl_signed"].__setitem__(2, -1),
            "phase_seam": lambda p: p["sides"][0].update(cut_phase=f64(0.4)),
            "bad_normal": lambda p: p["interface"]["cell_rows_A"][2].__setitem__(1, f64(1.0)),
            "infinity": lambda p: p.update(alpha="000000000000f07f"),
            "refl": lambda p: p["sides"][0]["rotation"][0].__setitem__(0, f64(-1.0)),
            "unknown_field": lambda p: p.update(extra=True),
        }
        for name, mutate in cases.items():
            with self.subTest(name=name):
                body = unlike_nonzero()
                mutate(body)
                with self.assertRaises(FiniteArtifactError):
                    self.read(body)

    def test_canonical_digest_future_version_duplicate_keys_and_bounds(self):
        canonical = envelope(unlike_nonzero())
        variants = [
            canonical.replace(b'"version":1', b'"version":2'),
            canonical.replace(b'"version":1', b'"version":true'),
            canonical.replace(b'"version":1', b'"version":1,"version":1'),
            canonical.replace(b'"image_z":0', b'"image_z":1', 1),
            canonical.replace(b'"version":1', b'"version":1.0'),
            canonical.replace(b'"version":1', b'"version":12345678901234567'),
            canonical.rstrip(),
        ]
        for invalid in variants:
            with self.subTest(invalid=invalid[-20:]):
                self.path.write_bytes(invalid)
                with self.assertRaises(FiniteArtifactError):
                    read_artifact(self.path)
        self.path.write_bytes(canonical)
        with patch("finite_artifact.MAX_BYTES", len(canonical) - 1):
            with self.assertRaisesRegex(FiniteArtifactError, "byte bound"):
                read_artifact(self.path)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "POSIX nonregular-file probe")
    def test_refuse_fifo_without_waiting_for_a_writer(self):
        artifact = self.read(unlike_nonzero())
        fifo = Path(self.dir.name) / "pipe"
        os.mkfifo(fifo)
        self.assertEqual(verify_replay_source(artifact, "A", fifo).status, SourceStatus.UNREADABLE)
        with self.assertRaisesRegex(FiniteArtifactError, "regular"):
            read_artifact(fifo)

    def test_float_wire_preserves_negative_zero(self):
        body = unlike_nonzero()
        body["interface"]["positions_A"][0][2] = f64(-0.0)
        self.assertEqual(struct.pack("<d", self.read(body).geometry.positions_A[0][2]),
                         struct.pack("<d", -0.0))


if __name__ == "__main__":
    unittest.main()
