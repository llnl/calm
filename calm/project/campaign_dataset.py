"""Dataset stage input selection from declared or current-attempt evidence."""

from calm.interface.energy.standalone import InterfacialEnergyResult
from calm.interface.refinement.relaxation import EnergyResult, RelaxationResult
from calm.project.campaign_declarations import _DATASET_SCHEMAS
from calm.project.snapshot_dataset import check_settings, check_source
from calm.project.storage.store import _validate_name
from calm.types import LearningSample


def dataset_name(campaign_name, case, settings):
    return _validate_name(case.dataset_name if case.dataset_name is not None else
                          settings.dataset_name_template.format(campaign=campaign_name, case=case.name))


def validate_dataset_case(case, settings, states, relaxations, explicit):
    stages = settings.stages
    if "dataset" not in stages:
        if explicit:
            raise ValueError("initial_dataset_results requires the dataset stage.")
        return
    mode = settings.dataset_source
    if mode is None or settings.dataset_settings is None:
        raise ValueError("The dataset stage requires dataset_source and dataset_settings.")
    check_settings(settings.dataset_settings)
    if mode != "explicit" and settings.dataset_settings.schema != _DATASET_SCHEMAS[mode]:
        raise ValueError(f"Campaign dataset source {mode!r} requires schema {_DATASET_SCHEMAS[mode]!r}.")
    if explicit and mode != "explicit":
        raise ValueError("initial_dataset_results is unused without explicit dataset source mode.")
    if case.initial_search is not None and "build" not in stages:
        raise ValueError("initial_search is unused without a build stage.")
    if states and relaxations:
        raise ValueError("Declare only one initial interface or relaxation population.")
    if relaxations and any(stage in stages for stage in ("build", "refine", "relax")):
        raise ValueError("initial_relaxations is unused with build, refine, or relax stages.")
    if states and not (any(stage in stages for stage in ("refine", "relax", "energy")) or mode == "interface"):
        raise ValueError("initial_interfaces is unused by this dataset campaign.")
    if relaxations and not ("energy" in stages or mode == "interface"):
        raise ValueError("initial_relaxations is unused by this dataset campaign.")
    if any(not result.converged or result.interface is None for result in relaxations):
        raise ValueError("Campaign initial_relaxations must be converged.")
    if mode == "explicit":
        if not explicit:
            raise ValueError("Explicit dataset source requires initial_dataset_results.")
    elif mode == "interface":
        if not (states or relaxations or "build" in stages):
            raise ValueError("Interface dataset source requires initial states or a build stage.")
    else:
        if "energy" not in stages:
            raise ValueError(f"Dataset source {mode!r} requires the energy stage.")
        if mode == "thermodynamic" and settings.energy_convention is None:
            raise ValueError("Thermodynamic dataset source requires an energy convention.")
        if mode == "learning" and not ("relax" in stages or relaxations):
            raise ValueError("Learning dataset source requires a relax stage or explicit initial_relaxations.")
        if mode == "learning" and settings.reference_settings is not None:
            raise ValueError("Learning dataset source does not support manual thermodynamic references.")


def validate_explicit_source(source, settings, a, b):
    check_source(settings, source)
    if isinstance(source, LearningSample):
        if not isinstance(source.relaxation, RelaxationResult) or not isinstance(source.raw_energy, EnergyResult):
            raise TypeError("LearningSample requires typed relaxation and raw energy results.")
        _check_pair(source.raw_energy, a, b)
        if source.thermodynamic is not None:
            if not isinstance(source.thermodynamic, InterfacialEnergyResult):
                raise TypeError("LearningSample requires typed thermodynamic evidence.")
            _check_pair(source.thermodynamic, a, b)
        _check_pair(source.relaxation.input_interface, a, b)
        source = source.relaxation
    _check_pair(source, a, b)


def _check_pair(source, a, b):
    if isinstance(source, InterfacialEnergyResult):
        source = source.energy
    if isinstance(source, EnergyResult):
        source = source.interface
    if isinstance(source, RelaxationResult):
        source = source.terminal_interface
    if (source.surface_a.scientific_id, source.surface_b.scientific_id) != (a.scientific_id, b.scientific_id):
        raise ValueError("Initial dataset source does not match the exact ordered case surfaces.")


def dataset_population(settings, case, outcomes, closure, refinement_terminal):
    mode = settings.dataset_source
    if mode == "explicit":
        return case.initial_dataset_results
    if mode == "interface":
        for outcome in reversed(outcomes):
            if outcome.status != "completed":
                continue
            if outcome.stage == "relax":
                return tuple(item.interface for item in outcome.results)
            if outcome.stage == "refine":
                return refinement_terminal(outcome.results, settings, len(outcome.inputs))
            if outcome.stage == "build":
                return outcome.results
        return case.initial_interfaces or tuple(item.interface for item in case.initial_relaxations)
    energy = next(outcome for outcome in outcomes if outcome.stage == "energy" and outcome.status == "completed")
    if mode == "raw_energy":
        return tuple(item for item in energy.results if isinstance(item, EnergyResult))
    if mode == "thermodynamic":
        return tuple(item for item in energy.results if isinstance(item, InterfacialEnergyResult))
    # Energy retains the exact ordered inputs; derived results retain their raw object.
    raw_results = tuple(item for item in energy.results if isinstance(item, EnergyResult))
    derived = {closure(item.energy)[1]: item for item in energy.results if isinstance(item, InterfacialEnergyResult)}
    if len(energy.inputs) != len(raw_results) or not all(isinstance(item, RelaxationResult) for item in energy.inputs):
        raise ValueError("Learning dataset requires exact relaxation inputs for each raw energy result.")
    return tuple(LearningSample(relax, raw, derived.get(closure(raw)[1]))
                 for relax, raw in zip(energy.inputs, raw_results, strict=True))
