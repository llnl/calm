"""The same structural descriptors serve standalone objects and project rows."""

from __future__ import annotations

from collections import Counter

from calm.structure.characterization import (
    CHARACTERIZATION_POLICY_VERSION,
    MATERIAL_CELL_VOLUME_FORMULA,
    MATERIAL_MASS_DENSITY_FORMULA,
    MATERIAL_VOLUME_PER_ATOM_FORMULA,
    MATERIAL_VOLUME_PER_FORMULA_UNIT_FORMULA,
    SURFACE_AREA_FORMULA,
    SURFACE_CELL_HEIGHT_FORMULA,
    SURFACE_VACUUM_FORMULA,
    composition_counts,
    material_characterization_data,
    reduce_composition,
    surface_characterization_data,
    planar_cell_geometry,
    round_characterization_value,
)

_COMMON = {
    "n_atoms": (int, None, "Total number of atoms in the selected cell."),
    "n_formula_units": (
        int,
        None,
        "Greatest common divisor of the cell composition counts.",
    ),
    "reduced_formula": (
        str,
        None,
        "Empirical formula of the selected cell in ASE metal order.",
    ),
}
_PLANAR = {
    "area_A2": (float, "Å²", SURFACE_AREA_FORMULA),
    "cell_height_A": (float, "Å", SURFACE_CELL_HEIGHT_FORMULA),
}
FIELDS = {
    "materials": {
        **_COMMON,
        **{
            f"lattice_{axis}_A": (float, "Å", f"Length of cell vector {axis}.")
            for axis in "abc"
        },
        **{
            f"{angle}_deg": (float, "°", f"Angle between cell vectors {axes}.")
            for angle, axes in (
                ("alpha", "b and c"),
                ("beta", "a and c"),
                ("gamma", "a and b"),
            )
        },
        "cell_volume_A3": (float, "Å³", MATERIAL_CELL_VOLUME_FORMULA),
        "volume_per_atom_A3": (float, "Å³", MATERIAL_VOLUME_PER_ATOM_FORMULA),
        "volume_per_formula_unit_A3": (
            float,
            "Å³",
            MATERIAL_VOLUME_PER_FORMULA_UNIT_FORMULA,
        ),
        "total_mass_amu": (
            float,
            "u",
            "Sum of ASE atomic masses in the selected cell.",
        ),
        "mass_density_g_cm3": (float, "g/cm³", MATERIAL_MASS_DENSITY_FORMULA),
        "spacegroup_symbol": (
            str,
            None,
            "International symbol from bulk standardization.",
        ),
        "spacegroup_number": (
            int,
            None,
            "International number from bulk standardization.",
        ),
        "crystal_system": (str, None, "Crystal system assigned by space group number."),
    },
    "surfaces": {
        **_COMMON,
        **_PLANAR,
        "symmetric_termination": (
            bool,
            None,
            "Equality of normalized top and bottom labels only.",
        ),
        "slab_thickness_A": (
            float,
            "Å",
            "Projected atomic span of the selected cut before wrapping.",
        ),
        "vacuum_A": (float, "Å", SURFACE_VACUUM_FORMULA),
        "bulk_formula_units": (
            int,
            None,
            "Exact positive integer multiple of parent composition, if one exists.",
        ),
        "max_complete_bulk_formula_units": (
            int,
            None,
            "Minimum whole number of parent units across species.",
        ),
        "bulk_composition_compatible": (
            bool,
            None,
            "Whether the slab consists of complete parent formula units.",
        ),
        "reservoir_status": (
            str,
            None,
            "Composition reference requirement for excess atoms.",
        ),
        "requires_chemical_potential_reservoir": (
            bool,
            None,
            "Whether exact parent formula units alone cannot account for this slab.",
        ),
    },
    "structures": {
        **_COMMON,
        **_PLANAR,
        "gap_A": (float, "Å", "Prescribed A-top to B-bottom gap at construction."),
        "periodic_gap_A": (
            float,
            "Å",
            "Prescribed B-top to A-bottom gap across the periodic boundary at construction.",
        ),
        "strain_a_rms": (
            float,
            "1",
            "A in-plane RMS principal Hencky strain at construction.",
        ),
        "strain_b_rms": (
            float,
            "1",
            "B in-plane RMS principal Hencky strain at construction.",
        ),
        "alpha": (
            float,
            "1",
            "Strain partition. Zero leaves A unstretched and one leaves B unstretched.",
        ),
        "registry_u": (
            float,
            "1",
            "First fractional registry coordinate at construction.",
        ),
        "registry_v": (
            float,
            "1",
            "Second fractional registry coordinate at construction.",
        ),
        "termination_b_top": (
            str,
            None,
            "Top contact label on B across the periodic boundary.",
        ),
        "termination_a_bottom": (
            str,
            None,
            "Bottom contact label on A across the periodic boundary.",
        ),
    },
}


def _annotate(family, data, state):
    fields = FIELDS[family]
    data.update(
        source_state=state,
        method_version=CHARACTERIZATION_POLICY_VERSION,
        units={key: unit for key, (_, unit, _) in fields.items() if unit is not None},
        definitions={key: text for key, (_, _, text) in fields.items()},
        missing_reasons={
            key: data.get("reservoir_reason")
            if key == "bulk_formula_units"
            else "unavailable in source state"
            for key in fields
            if data.get(key) is None
        },
    )
    return data


def material_data(
    atoms, state, standardization, frame="source", *, masses_excluded=False
):
    data = material_characterization_data(
        atoms,
        kind=state,
        derived={
            "spacegroup_number": standardization["spacegroup_number"],
            "spacegroup_symbol": standardization["international_symbol"],
        },
    )
    data["frame"] = frame
    _annotate("materials", data, state)
    if masses_excluded:
        data["provenance"]["total_mass_source"] = "original_only"
        for key in ("total_mass_amu", "mass_density_g_cm3"):
            data[key] = None
            data["missing_reasons"][key] = (
                "Explicit masses retained on the source frame only."
            )
    return data


def surface_data(
    atoms, parent, miller, top, bottom, shift, layers, thickness=None, vacuum=None
):
    composition = composition_counts(parent)
    formula = parent.get_chemical_formula(mode="metal", empirical=True)
    data = surface_characterization_data(
        atoms,
        parent_characterization={
            "composition": composition,
            "reduced_formula": formula,
        },
        material=formula,
        miller=miller,
        termination_top=top,
        termination_bottom=bottom,
        termination_shift=shift,
        layers=layers,
    )
    data["parent_composition"] = composition
    if thickness is not None and vacuum is not None:
        for field, value in (("slab_thickness_A", thickness), ("vacuum_A", vacuum)):
            data[field] = round_characterization_value(value)
            data["provenance"]["geometry_sources"][field] = "selected_cut"
    return _annotate("surfaces", data, "isolated_slab")


def interface_data(
    atoms,
    stage,
    settings,
    strain,
    a_indices,
    b_indices,
    a_top,
    b_bottom,
    b_top,
    a_bottom,
):
    """Report actual cell geometry and the two ordered construction contacts."""
    area, height, _ = planar_cell_geometry(atoms)
    composition = composition_counts(atoms)
    reduced, units = reduce_composition(composition)
    if (
        sorted([*a_indices, *b_indices]) != list(range(len(atoms)))
        or not len(a_indices)
        or not len(b_indices)
    ):
        raise ValueError("Interface sides must partition the full atom list.")
    symbols = atoms.get_chemical_symbols()
    u, v = settings["translation"]
    data = dict(
        schema="calm.interface_characterization.v1",
        provenance={
            "geometry": "current ASE cell",
            "strain": "construction",
            "gaps": "construction",
            "registry": "construction",
        },
        stage=stage,
        n_atoms=len(atoms),
        n_formula_units=units,
        composition=composition,
        reduced_composition=reduced,
        reduced_formula=atoms.get_chemical_formula(mode="metal", empirical=True),
        composition_a=dict(Counter(symbols[i] for i in a_indices)),
        composition_b=dict(Counter(symbols[i] for i in b_indices)),
        area_A2=round_characterization_value(area),
        cell_height_A=round_characterization_value(height),
        termination_a=a_top,
        termination_b=b_bottom,
        termination_b_top=b_top,
        termination_a_bottom=a_bottom,
        contacts=((a_top, b_bottom), (b_top, a_bottom)),
        gap_A=settings["gap"],
        periodic_gap_A=settings["periodic_gap"],
        alpha=settings["alpha"],
        strain_a_rms=strain["E_A_rms"],
        strain_b_rms=strain["E_B_rms"],
        registry_u=u,
        registry_v=v,
    )
    return _annotate("structures", data, stage)
