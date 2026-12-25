"""Project comparable energy groups from the v3 evidence graph, without calculators.

The group is a conservative comparison label for already derived results. It
does not authorize reuse of a reference state or derive a new energy.
"""

from __future__ import annotations

_RAW = "s.kind IN ('energy_result','strain_scan_raw_energy')"
_DERIVED = "s.kind='interfacial_energy_result'"


def result_source() -> str:
    """Return one-to-one joins following the raw target and ordered references.

    Append after FROM snapshots s. Left joins preserve non-energy result rows.
    Every dependency lookup uses the full owner, role and ordinal key.
    """
    return f"""
    LEFT JOIN snapshot_edges ce_raw ON {_DERIVED}
        AND ce_raw.owner_id=s.content_id AND ce_raw.role='energy' AND ce_raw.ordinal=0
    LEFT JOIN snapshots cr ON cr.content_id=CASE WHEN {_RAW} THEN s.content_id
        ELSE ce_raw.dependency_id END AND cr.kind IN ('energy_result','strain_scan_raw_energy')
    LEFT JOIN snapshot_edges ce_target ON ce_target.owner_id=cr.content_id
        AND ce_target.role='interface' AND ce_target.ordinal=0
    LEFT JOIN snapshots ci ON ci.content_id=ce_target.dependency_id AND ci.kind='interface'
    LEFT JOIN snapshot_edges ce_refs ON {_DERIVED} AND ce_refs.owner_id=s.content_id
        AND ce_refs.role='references' AND ce_refs.ordinal=0
    LEFT JOIN snapshots cf ON cf.content_id=ce_refs.dependency_id AND cf.kind='reference_energy_set'
    LEFT JOIN snapshot_edges ce_a ON ce_a.owner_id=cf.content_id
        AND ce_a.role='reference_a' AND ce_a.ordinal=0
    LEFT JOIN snapshot_edges ce_b ON ce_b.owner_id=cf.content_id
        AND ce_b.role='reference_b' AND ce_b.ordinal=0
    """


def result_fields() -> dict[str, str]:
    """SQL scalar expressions for use with result_source().

    Non-energy records have NULL projections. The raw cell total and the
    normalized derived value are mutually exclusive. Group by the complete
    JSON object, including element counts, ordered reference content IDs and
    relaxation controls. Missing graph dependencies yield no comparison group.
    """
    # SQLite extracts JSON Booleans as 0/1. Keep historical names visible,
    # but never project a numeric comparison for a flag in either wire format.
    derived = f"""({_DERIVED} AND CASE
        WHEN json_extract(cf.payload,'$.origin')='manual_reference_settings'
        THEN NOT EXISTS (
            SELECT 1 FROM json_each(cf.payload,'$.manual_evidence.declared_settings') d
            WHERE d.key IN ('surface_a_total_energy_eV','surface_b_total_energy_eV',
                            'bulk_a_eV_per_formula_unit','bulk_b_eV_per_formula_unit')
              AND CASE WHEN d.type='object'
                  THEN json_type(d.value,'$.__calm_identity_scalar_v1__.value') IN ('true','false')
                  ELSE d.type IN ('true','false') END
        ) ELSE 1 END)"""
    quantity = f"""CASE WHEN {_RAW} THEN 'total_energy'
        WHEN {derived} THEN json_extract(s.payload,'$.quantity') END"""
    unit = f"CASE WHEN {_RAW} THEN 'eV' WHEN {derived} THEN 'J/m²' END"
    relaxation = '$.atoms_info."calm:relaxation_calculator_uid"'
    group = f"""CASE WHEN ci.content_id IS NOT NULL AND
        ({_RAW} OR ({derived} AND ce_a.dependency_id IS NOT NULL
                              AND ce_b.dependency_id IS NOT NULL))
        THEN json_object(
            'quantity', {quantity}, 'unit', {unit},
            'calculator', json_extract(cr.payload,'$.calculator_evidence'),
            'energy_settings', json_extract(cr.payload,'$.settings'),
            'composition', json((SELECT json_group_object(z,n) FROM (
                SELECT value AS z, count(*) AS n
                FROM json_each(ci.payload,'$.structure.atomic_numbers.values')
                GROUP BY value ORDER BY value))),
            'stage', json_extract(ci.payload,'$.stage'),
            'relaxation_protocol', json_extract(ci.payload,'{relaxation}.protocol'),
            'relaxation_settings', json_extract(ci.payload,'{relaxation}.settings'),
            'converged', json_extract(ci.payload,'{relaxation}.converged'),
            'reference_kind', json_extract(cf.payload,'$.reference_kind'),
            'reference_origin', json_extract(cf.payload,'$.origin'),
            'reference_a', ce_a.dependency_id, 'reference_b', ce_b.dependency_id,
            'convention', json_extract(cf.payload,'$.convention'),
            'normalization_area_A2', json_extract(s.payload,'$.normalization_area_A2'),
            'n_interfaces', json_extract(s.payload,'$.n_interfaces'),
            'denominator_A2', json_extract(s.payload,'$.denominator_A2')
        ) END"""
    return {
        "quantity": quantity,
        "unit": unit,
        "total_energy_eV": f"CASE WHEN {_RAW} THEN json_extract(s.payload,'$.total_energy_eV') END",
        "value_J_per_m2": f"CASE WHEN {derived} THEN json_extract(s.payload,'$.value_J_per_m2') END",
        "comparison_group": group,
    }
