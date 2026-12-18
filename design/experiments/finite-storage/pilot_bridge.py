"""Convert the reviewed S04A fixture, solely for testing the new reader."""

import json
from pathlib import Path
import math

import numpy as np

from finite_artifact import envelope, f64


def exact_geo(source):
    return {
        "atomic_numbers": source["numbers"], "pbc": source["pbc"],
        "cell_rows_A": [[f64(v) for v in row] for row in source["cell_rows_A"]],
        "positions_A": [[f64(v) for v in row] for row in source["positions_A"]],
    }


def _frame(hkl_standard, rotation, *, basis, basis_hkl, basis_cell):
    return {"basis": basis, "standardized_hkl_signed": hkl_standard,
            "basis_hkl_signed": basis_hkl,
            "basis_cell_rows_A": [[f64(v) for v in row] for row in basis_cell],
            "rotation_to_slab": [[f64(v) for v in row] for row in rotation]}


def from_self_pilot(old):
    if old["schema"] != "calm.experimental.oblique-self-interface" or old["version"] != 1:
        raise ValueError("Expected S04A only; not a production format converter.")
    placement, matching, gap = (old[k] for k in ("placement", "matching", "selected_gap"))
    sides = []
    for side in ("A", "B"):
        if matching[f"N_{side}3"] != [[1, 0, 0], [0, 1, 0], [0, 0, 1]]:
            raise ValueError("S04A bridge requires its identity integer map.")
        cut_phase = gap["cut_fractional"][0] / gap["cut_fractional"][1]
        sides.append({
            "source_sha256": old["source"]["cif_sha256"],
            "signed_frame": _frame(old["source"]["conventional_miller_signed"],
                                   old["source"]["oriented_rotation"],
                                   basis="primitive_cartesian",
                                   basis_hkl=old["source"]["primitive_miller_signed"],
                                   basis_cell=old["source"]["primitive_cell_rows_A"]),
            "cut_phase": f64(cut_phase),
            "cut_gap_unwrapped": [f64(a / b) for a, b in gap["bracket_fractional"]],
            "repeat_count": old["boundary_transform"]["layers"],
            "raw_cut": exact_geo(old["oblique_source_cut"]),
            "finite_boundary": exact_geo(old["finite_boundary_slab"]),
            "integer_map_col": [[1, 0], [0, 1]],
            "rotation": [[f64(v) for v in row[:2]] for row in matching[f"R_{side}3"][:2]],
            "deformation": [[f64(v) for v in row[:2]] for row in matching[f"F_{side}3"][:2]],
            "witnesses": [[i, j, 0, 0] for j, i in enumerate(placement[f"{side}_indices"])],
        })
    return {
        "sides": sides, "interface": exact_geo(old["interface"]),
        "build_algorithm": "finite-affine-registry-v1",
        "match_key": matching["selected_pair_key"],
        "strain_cap": f64(matching["settings"]["eps_principal_max"]),
        "alpha": f64(matching["alpha"]),
        "registry_frac": [f64(v) for v in placement["registry_fractional"]],
        "gaps_A": [f64(placement[k]) for k in ("gap_A", "periodic_gap_A")],
        "contacts": [
            {
                "before": c["before_face"], "after": c["after_face"],
                "image_z": c["after_periodic_image_z"],
                "top_indices": c["top_indices"], "bottom_indices": c["bottom_indices"],
                "gap_A": f64(c["normal_gap_A"]),
            } for c in placement["ordered_contacts"]
        ],
    }


def _cell_of_archived_cifs(cif):
    """Cell-only helper for the two archived inputs; not a general CIF reader."""
    required = {f"_cell_length_{c}" for c in "abc"} | {
        f"_cell_angle_{a}" for a in ("alpha", "beta", "gamma")
    }
    fields = {}
    for line in cif.splitlines():
        tokens = line.split()
        if tokens and tokens[0] in required:
            if len(tokens) != 2 or tokens[0] in fields:
                raise ValueError("Unexpected cell line in archived fixture.")
            fields[tokens[0]] = float(tokens[1].split("(")[0])
    if fields.keys() != required:
        raise ValueError("Incomplete archived fixture cell.")
    a, b, c = (fields[f"_cell_length_{k}"] for k in "abc")
    alpha, beta, gamma = (math.radians(fields[f"_cell_angle_{k}"])
                          for k in ("alpha", "beta", "gamma"))
    cx = c * math.cos(beta)
    cy = c * (math.cos(alpha) - math.cos(beta) * math.cos(gamma)) / math.sin(gamma)
    return [[a, 0, 0], [b * math.cos(gamma), b * math.sin(gamma), 0],
            [cx, cy, math.sqrt(c*c-cx*cx-cy*cy)]]


def _recover_witnesses(archive, side):
    """Recover exact coset labels once in the fixture bridge, never on load.

    Solve each finished Cartesian coordinate back to a source atom and
    integer lateral image; the reader later checks the resulting witness
    forward without making a new candidate or building geometry.
    """
    match = archive["matching"]
    out = archive["interface"]
    src = archive[f"source_{side}"]["finite"]
    output = np.asarray(out["positions_A"])
    source = np.asarray(src["positions_A"])
    source_lat = np.asarray(src["cell_rows_A"])[:2, :2].T
    target_lat = np.asarray(out["cell_rows_A"])[:2, :2].T
    rotate = np.asarray(match[f"R_{side}"])[:2, :2]
    deform = np.asarray(match[f"F_{side}"])[:2, :2]
    members = archive["assembly"][f"indices_{side}"]
    frac = archive["assembly"]["registry_fractional"] if side == "B" else [0.0, 0.0]
    wz = min(output[i, 2] for i in members) - min(source[:, 2])
    records = []
    for i in members:
        xy = np.linalg.solve(deform @ rotate, output[i, :2] - target_lat @ frac)
        options = []
        for j, pos in enumerate(source):
            if out["numbers"][i] != src["numbers"][j] or abs(output[i, 2] - pos[2] - wz) > 2e-8:
                continue
            coord = np.linalg.solve(source_lat, xy - pos[:2])
            lift = np.rint(coord).astype(int)
            if np.max(np.abs(source_lat @ (coord - lift))) <= 2e-8:
                options.append([i, j, *map(int, lift)])
        if len(options) != 1:
            raise ValueError(f"Expected a unique source/coset witness for side {side} atom {i}.")
        records.append(options[0])
    return records


def from_unlike_pilot(old):
    if (old["schema"] != "calm.experimental.oblique-unlike-interface"
            or type(old["version"]) is not int or old["version"] != 1):
        raise ValueError("Expected S04B only; not a production format converter.")
    matching, assembly = old["matching"], old["assembly"]
    sides = []
    for side in "AB":
        src = old[f"source_{side}"]
        sides.append({
            "source_sha256": src["cif_sha256"],
            "signed_frame": _frame(src["signed_miller_standardized"], src["rotation_from_CIF_to_slab"],
                                   basis="source_cif_cartesian", basis_hkl=src["signed_miller_CIF"],
                                   basis_cell=_cell_of_archived_cifs(src["cif"])),
            "cut_phase": f64(src["cut_fractional"]),
            "cut_gap_unwrapped": [f64(v) for v in src["cut_bracket_fractional"]],
            "repeat_count": 1,
            "raw_cut": exact_geo(src["oblique"]), "finite_boundary": exact_geo(src["finite"]),
            "integer_map_col": [row[:2] for row in matching[f"N_{side}"][:2]],
            "rotation": [[f64(v) for v in row[:2]] for row in matching[f"R_{side}"][:2]],
            "deformation": [[f64(v) for v in row[:2]] for row in matching[f"F_{side}"][:2]],
            "witnesses": _recover_witnesses(old, side),
        })
    return {"sides": sides, "interface": exact_geo(old["interface"]),
            "build_algorithm": "finite-affine-registry-v1", "match_key": matching["selected_key"],
            "strain_cap": f64(matching["settings"]["eps_principal_max"]),
            "alpha": f64(matching["alpha"]),
            "registry_frac": [f64(v) for v in assembly["registry_fractional"]],
            "gaps_A": [f64(v) for v in assembly["normal_gaps_A"]],
            "contacts": [
                {"before": c["before_face"], "after": c["after_face"],
                 "image_z": c["after_periodic_image_z"], "top_indices": c["top_indices"],
                 "bottom_indices": c["bottom_indices"], "gap_A": f64(c["normal_gap_A"])}
                for c in assembly["ordered_contacts"]
            ]}

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def self_fixture():
    return json.loads((FIXTURES / "albite-self.json").read_bytes())


def unlike_fixture():
    return json.loads((FIXTURES / "albite-anorthite.json").read_bytes())


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=("self", "unlike"))
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    body = (from_self_pilot(self_fixture()) if args.kind == "self"
            else from_unlike_pilot(unlike_fixture()))
    with args.output.open("xb") as out:
        out.write(envelope(body))
