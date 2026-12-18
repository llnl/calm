"""Run the single named S04B albite/anorthite evidence case, not a public codec."""

import argparse
import json
import warnings
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import numpy as np
from ase.io import read

from calm.bulk.bulk import Bulk
from calm.interface._oblique_pilot import (
    _array_record,
    _contact,
    _dump,
    _finite_boundary,
    _read_bounded,
    _runtime,
    _viewer_bytes,
)
from calm.interface.building._kernel import _embed_2x2_in_3x3, build_interface_atoms
from calm.interface.config import PrototypeSearchConfig
from calm.interface.matching.search import search_primitive_match_classes
from calm.interface._oblique_pilot import _FiniteSlabInput
from calm.interface.refinement.strain import compute_strain_2d
from calm.slab.oriented._finite_cut import _measure_cut, _repeated_block
from calm.slab.oriented._finite_halfspace_family import _audit_family

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures/material/bravais"
SOURCES = (
    ("albite", "9001630", "ac35bfe7c2b1bae01a6f7f867ab3ee37ce18a1ba0ff063162973a279de0c6eff", (2, 0, 1), (1, 1, 1)),
    ("anorthite", "1000034", "1ee0860a9584f93928755619478339b8d6e361957f54a6ca69ff86903180ae14", (1, 0, 1), (-1, 0, -2)),
)
SCHEMA = "calm.experimental.oblique-unlike-interface"
VERSION = 1
REGISTRY = (0.25, 0.125)
GAPS_A = (1.7, 3.3)
STRAIN_LIMIT = 0.04
ALPHA = 0.5
PAIR_KEY = (-1, -2, 1, 0, 1, 1, 0, 1)
SNAPSHOT = "albite-anorthite.json"
VIEWER = "interface.extxyz"
MAT_TOL = 2e-8


def _source_cut(cif, source, side):
    name, cod_id, digest, hkl_raw, hkl_standard = source
    if sha256(cif).hexdigest() != digest:
        raise ValueError(f"Unexpected {name} CIF digest.")
    # The file explicitly lists identity and inversion and uses Spacegroup 2.
    # ASE's generic triclinic setting warning is redundant for this exact file.
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="crystal system 'triclinic' is not interpreted for space group Spacegroup")
        raw = read(BytesIO(cif), format="cif", fractional_occupancies=True)
    parent = Bulk(raw)
    one = _repeated_block(parent, hkl_standard, None, 1, reduce_inplane=True)
    bulk_info = json.loads(parent.conv.info["calm_bulk_canonicalization_transforms_json"])
    c_to_s = np.asarray(one.transforms.R_conv_to_slab)
    rotation = c_to_s @ np.asarray(bulk_info["rigid_rotation_standardized_cart"])
    n_raw = np.linalg.solve(raw.cell.array, hkl_raw)
    if not np.allclose(rotation @ (n_raw / np.linalg.norm(n_raw)), [0, 0, 1], rtol=0, atol=MAT_TOL):
        raise ValueError("CIF and standardized Miller settings no longer describe the same signed normal.")
    if np.linalg.norm(one.block.cell[2, :2]) <= 1e-7:
        raise ValueError("The selected repeat ceased to be oblique.")
    if side == "A":
        audit = _audit_family(parent, hkl=hkl_standard)
        index = 10
        if len(audit.gaps) != 26 or any((index,) not in face.classes for face in audit.faces):
            raise ValueError("Albite S03 gap certificate changed.")
        gap = audit.gaps[index]
        bracket = [float(gap.lower), float(gap.upper)]
        phase = float(gap.cut)
        semantics = "S03 directed singleton at gap ordinal 10"
    else:
        # A reproducible geometric choice, not a termination classification.
        # Choose the occupied-plane gap enclosing quarter phase, then take
        # its midpoint. Check its aperture before introducing any padding.
        positions = np.sort(one.block.get_scaled_positions(wrap=False)[:, 2] % 1)
        index = int(np.searchsorted(positions, 0.25))
        if not 0 < index < len(positions):
            raise ValueError("Anorthite quarter phase no longer brackets an interior gap.")
        bracket = list(positions[index-1:index+1])
        if not bracket[0] < 0.25 < bracket[1]:
            raise ValueError("Anorthite quarter phase lies on an occupied plane.")
        phase = sum(bracket) / 2
        semantics = "midpoint of occupied-plane gap containing quarter phase; not classified"
    if (bracket[1] - bracket[0]) * one.block.cell[2, 2] <= 1e-5:
        raise ValueError("Selected gap is too narrow for this experiment.")
    cut, span = _measure_cut(one, one, phase, repeat_count=1)
    finite = _finite_boundary(cut)
    return finite, {
        "name": name,
        "cod_id": cod_id,
        "cif_sha256": digest,
        "cif": cif.decode("utf-8"),
        "signed_miller_CIF": hkl_raw,
        "signed_miller_standardized": hkl_standard,
        "rotation_from_CIF_to_slab": rotation.tolist(),
        "cut_fractional": phase,
        "cut_bracket_fractional": bracket,
        "cut_selection": semantics,
        "normal_closure_claimed": False,
        "span_A": span,
        "oblique": _array_record(cut),
        "finite": _array_record(finite),
    }


def build_demo(cifs):
    (a, src_a), (b, src_b) = (
        _source_cut(cif, source, side)
        for cif, source, side in zip(cifs, SOURCES, "AB", strict=True)
    )
    config = PrototypeSearchConfig(
        k_max=2,
        eps_principal_max=STRAIN_LIMIT,
        N_at_max=250,
        surface_symmetry_mode="identity_only",
    )
    result = search_primitive_match_classes(_FiniteSlabInput(a), _FiniteSlabInput(b), config)
    chosen, = (c.representative for c in result.match_classes if c.pair_key == PAIR_KEY)
    na, nb = (_embed_2x2_in_3x3(n, dtype="int") for n in (chosen.build_N_A, chosen.build_N_B))
    ra, rb = (_embed_2x2_in_3x3(r, dtype="float") for r in (chosen.build_R_A, chosen.build_R_B))
    strain = compute_strain_2d(ra @ a.cell.array.T @ na, rb @ b.cell.array.T @ nb, alpha=ALPHA)
    built = build_interface_atoms(
        a, b, N_A3=na, N_B3=nb, R_A3=ra, R_B3=rb,
        F_A=strain.F_A, F_B=strain.F_B, translation_frac=REGISTRY,
        z_padding=GAPS_A[0], periodic_gap=GAPS_A[1],
    )
    ia, ib = built.lower_indices, built.upper_indices
    contacts = [
        _contact(built.atoms, ia, ib, image=0, expected_gap=GAPS_A[0]),
        _contact(built.atoms, ib, ia, image=1, expected_gap=GAPS_A[1]),
    ]
    viewer = _viewer_bytes(built.atoms, ia)
    data = {
        "schema": SCHEMA, "version": VERSION, "runtime": _runtime(),
        "source_A": src_a, "source_B": src_b,
        "matching": {
            "settings": config.to_dict(), "implementation": result.implementation,
            "all_keys": [c.pair_key for c in result.match_classes],
            "selected_key": PAIR_KEY,
            "N_A": na.tolist(), "N_B": nb.tolist(), "R_A": ra.tolist(), "R_B": rb.tolist(),
            "F_A": strain.F_A.tolist(), "F_B": strain.F_B.tolist(), "alpha": ALPHA,
            "raw_log_mismatch": chosen.ai_strain.principal_strains.tolist(),
        },
        "assembly": {
            "indices_A": ia.tolist(), "indices_B": ib.tolist(), "normal_gaps_A": GAPS_A,
            "ordered_contacts": contacts, "registry_fractional": REGISTRY,
        },
        "interface": _array_record(built.atoms), "viewer_sha256": sha256(viewer).hexdigest(),
    }
    return _dump(data), viewer


def reopen(directory):
    snapshot = _read_bounded(directory / SNAPSHOT)
    data = json.loads(snapshot)
    if type(data) is not dict or data.get("schema") != SCHEMA or type(data.get("version")) is not int or data["version"] != VERSION:
        raise ValueError("Not the supported experimental envelope.")
    if data.get("runtime") != _runtime():
        raise ValueError("Replay requires the recorded numerical environment.")
    rebuilt = build_demo(tuple(data[f"source_{s}"]["cif"].encode("utf-8") for s in "AB"))
    if (snapshot, _read_bounded(directory / VIEWER)) != rebuilt:
        raise ValueError("Experimental evidence differs from exact replay.")
    return rebuilt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--reopen", action="store_true")
    args = parser.parse_args()
    if args.reopen:
        reopen(args.directory)
    else:
        snapshots = build_demo(tuple((FIXTURES / f"{source[0]}.cif").read_bytes() for source in SOURCES))
        args.directory.mkdir()
        for name, content in zip((SNAPSHOT, VIEWER), snapshots, strict=True):
            (args.directory / name).write_bytes(content)


if __name__ == "__main__":
    main()
