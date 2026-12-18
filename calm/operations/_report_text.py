"""Short scientific outcomes from already computed values, without new queries."""

from __future__ import annotations

LABELS = {
    "generate_surfaces": "Surfaces",
    "optimize_bulk": "Bulk",
    "single_point": "Single point",
    "search_interfaces": "Search",
    "build": "Build",
    "scan_strain_partition": "Strain scan",
    "search_registry": "Registry",
    "relax_interface": "Relaxation",
    "evaluate_energy": "Raw energy",
    "evaluate_reference_energies": "References",
    "manual_reference_energies": "References",
    "derive_interfacial_energy": "Interfacial",
    "save": "Project",
    "export": "Export",
    "export_manifest": "Manifest",
    "calculate": "Calculation",
}
LONG = {
    "optimize_bulk", "single_point", "scan_strain_partition", "search_registry",
    "relax_interface", "evaluate_energy", "evaluate_reference_energies",
}


def ascii_line(line: str) -> str:
    line = line.replace("Å", "A").replace("²", "^2").replace("≤", "<=").replace("·", "|")
    return line.encode("ascii", "backslashreplace").decode("ascii")


def one_line(message: str) -> str:
    """Keep control characters out of redirected console output."""
    if message.isprintable():
        return message
    return "".join(c if c.isprintable() else ascii(c)[1:-1] for c in message)


def subject(operation, args, kwargs) -> str:
    if operation == "save":
        obj = args[1] if len(args) > 1 else kwargs.get("obj")
        kind = {
            "InterfaceSearchResult": "Search", "Interface": "Interface",
            "Material": "Material", "Surface": "Surface", "Inventory": "Query",
            "StrainPartitionScan": "Strain scan", "RegistrySearchResult": "Registry search",
            "RelaxationResult": "Relaxation", "InterfacialEnergyResult": "Interfacial energy",
            "EnergyResult": "Raw energy",
        }.get(type(obj).__name__, "Snapshot")
        return kind + " "
    if operation in ("scan_strain_partition", "search_registry", "relax_interface",
                     "evaluate_energy", "calculate"):
        index = 1 if operation == "calculate" else 0
        interface = args[index] if len(args) > index else kwargs.get("interface")
        if type(interface).__name__ == "Interface" and interface.candidate is not None:
            return f"Rank {interface.candidate.rank} · "
    return ""


def _surface(surface) -> str:
    hkl = surface.miller
    indices = ("" if all(0 <= x <= 9 for x in hkl) else " ").join(map(str, hkl))
    return f"{surface.material.formula} ({indices})"


def pair(a, b) -> str:
    return (f"{_surface(a)} top {a.termination_top} shift {a.termination_shift} / "
            f"{_surface(b)} bottom {b.termination_bottom} shift {b.termination_shift}")


def status(operation, result) -> str:
    if operation == "optimize_bulk":
        return "converged" if result.converged else "nonconverged"
    return getattr(result, "status", "completed")


def _search(report, result) -> str:
    pair_label = "" if report.progress else f"{report.pair} · "
    if not result.n_admitted:
        if report.area_exhausted:
            return pair_label + "No matches. Area bounds excluded every index pair. Review the index limit."
        return pair_label + "No matches. Review strain and size limits."
    if not result.n_retained:
        return pair_label + f"Complete · {result.n_admitted} admitted, 0 retained. Increase max_candidates."
    front = sum(1 for item in result if item.is_pareto)
    cap = f" · max_candidates={result.n_retained}" if result.truncated else ""
    return (f"{pair_label}Complete · {result.n_retained} of {result.n_admitted} matches retained"
            f"{cap} · {front} retained on front")


def _registry(result) -> str:
    if result.status == "failed":
        return "Initial evaluation failed. No proposals attempted. Inspect samples[0].failure."
    proposals = len(result.proposal_trace)
    failed = sum(1 for item in result.proposal_trace if item.evaluation_status == "failed")
    rejected = proposals - failed - result.n_accepted
    shift = result.best_translation
    hint = ". Inspect samples for failure details" if failed else ""
    return (f"{result.status.capitalize()} · initial + {proposals} proposals · "
            f"{result.n_accepted} accepted, {rejected} rejected, {failed} failed · "
            f"best sampled fractional shift ({shift[0]}, {shift[1]}){hint}")


def outcome(report, result) -> str:
    op = report.operation
    if op == "generate_surfaces":
        if not result:
            return "No registered terminations"
        noun = "termination" if len(result) == 1 else "terminations"
        return f"{_surface(result[0])} · {len(result)} {noun} · {result[0].layers} layers"
    if op == "search_interfaces":
        return _search(report, result)
    if op == "build":
        return (f"Rank {result.candidate.rank} · {result.n_atoms} atoms · {result.area_A2:.2f} Å² · "
                f"initial A/B gap {result.gap} Å · periodic B/A gap {result.periodic_gap} Å")
    if op == "scan_strain_partition":
        valid = sum(1 for point in result.points if point.status == "completed")
        best = "no best point" if result.best_point is None else f"best sampled alpha={result.best_point.alpha}"
        hint = ". Inspect points for failure details" if result.status == "partial" else ""
        return f"{result.status.capitalize()} · {valid}/{len(result.points)} valid · {best}{hint}"
    if op == "search_registry":
        return _registry(result)
    if op in ("relax_interface", "optimize_bulk"):
        residual = (result.optimizer_residual_eV_per_A if op == "relax_interface"
                    else result.max_optimizer_residual)
        state = "Converged" if result.converged else f"Not converged ({result.termination_reason})"
        threshold = result.settings.fmax
        shown = f"{residual:.5g}"
        if (float(shown) <= threshold) != (residual <= threshold) or float(shown) == threshold:
            shown = str(residual)
        return (f"{state} · {result.n_steps} steps · optimizer residual {shown} eV/Å "
                f"(target {threshold} eV/Å)")
    if op == "evaluate_energy":
        return f"Total {result.total_energy_eV:.8g} eV"
    if op in ("manual_reference_energies", "evaluate_reference_energies"):
        return f"{len(result.references)} references · {result.convention.formula}"
    if op == "derive_interfacial_energy":
        unit = "contact" if result.n_interfaces == 1 else "contacts"
        return f"{result.quantity.replace('_', ' ')} · {result.value_J_per_m2:.6g} J/m² · {result.n_interfaces} {unit}"
    if op == "save":
        return "saved"
    if op == "export":
        return "Wrote 1 file" if len(result) == 1 else f"Wrote {len(result)} files"
    if op == "export_manifest":
        return "Manifest written"
    return "Complete"
