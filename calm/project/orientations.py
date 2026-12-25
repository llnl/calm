"""Live study views over individual immutable search names and detached comparisons."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import copy
from dataclasses import dataclass
from pathlib import Path
import re
from typing import TYPE_CHECKING, Any

from calm.exceptions import UnsupportedOperationError
from calm.bulk.material import Material
from calm.interface.settings import SearchSettings
from calm.interface.model import CandidateCollection, InterfaceCandidate
from calm.interface.orientations import (
    Miller,
    OrientationSweep,
    Pair,
    _ordered_pairs,
    _orientation_results,
    _prepared_pairs,
)
from calm.interface.results import InterfaceSearchResult
from calm.operations.export import export
from calm.slab.surface import (
    Surface,
    _surface_material,
    _surface_miller,
    _thickness_target,
)
from calm.structure.standardization import exact_integer


if TYPE_CHECKING:
    from ase import Atoms
    from calm.project.snapshot_project import SnapshotProject


def _cut(surface: Surface) -> Miller:
    return tuple(surface.generation.get("requested_miller", surface.miller))


def _size(surface: Surface) -> tuple:
    generation = surface.generation
    return (
        generation["requested_layers"],
        generation["target_thickness_A"],
        generation["requested_vacuum_per_side_A"],
    )


def _compatible(project, search, seed, name):
    if not isinstance(search, InterfaceSearchResult):
        raise TypeError(f"{name} is not an interface search.")
    try:
        search.require_complete()
    except UnsupportedOperationError as exc:
        raise UnsupportedOperationError(
            f"Saved search {name} is incomplete or truncated. {exc}"
        ) from exc
    if (
        search.requested_settings != seed.requested_settings
        or search.settings != seed.settings
    ):
        raise ValueError(f"Incompatible search bounds for {name}.")
    for actual, expected in (
        (search.surface_a, seed.surface_a),
        (search.surface_b, seed.surface_b),
    ):
        if project._closure(actual.material)[1] != project._closure(expected.material)[
            1
        ] or _size(actual) != _size(expected):
            raise ValueError(
                f"Incompatible ordered materials or surface preparation for {name}."
            )


class SearchComparison:
    """Detached, ordered occurrences. Repeated search names retain repeated rows."""

    def __init__(self, project: SnapshotProject, names: Sequence[str], searches: Sequence[InterfaceSearchResult]):
        self._names = tuple(names)
        entries = {name: project.candidates(search=name)._plot_candidates() for name in dict.fromkeys(names)}
        for name, search in zip(names, searches, strict=True):
            for ordinal, (entry, candidate) in enumerate(zip(entries[name], search, strict=True)):
                if (entry.search != name or entry.ordinal != ordinal
                        or entry.details["occurrence_id"] != candidate.occurrence_id):
                    raise ValueError(f"Inconsistent comparison origin at {name}[{ordinal}].")
        self._origins = tuple(entry for name in names for entry in entries[name])
        self._empty = tuple(name for name in names if not entries[name])
        cuts = [(_cut(s.surface_a), _cut(s.surface_b)) for s in searches]
        self._pairs = tuple(
            pair for pair, search in zip(cuts, searches, strict=True) for _ in search
        )
        self._set_population(CandidateCollection(m for search in searches for m in search))

    def _set_population(self, candidates: CandidateCollection) -> None:
        self._candidates = candidates
        self._labels = tuple(entry.search for entry in self._origins)
        absent = set(self.names) - set(self._labels) - set(self._empty)
        self._excluded = tuple(name for name in self.names if name in absent)
        self._front = self.candidates.pareto(scope="collection")
        self._ids = frozenset(m.occurrence_id for m in self._front)
        self._members = frozenset(m.occurrence_id for m in self.candidates)

    def __repr__(self) -> str:
        return (f"SearchComparison({len(self.names)} searches, {len(self._empty)} empty, "
                f"{len(self.candidates)} matches, {len(self._front)} pooled front members)")

    @property
    def names(self) -> tuple[str, ...]:
        """Search names in declared order, including empty searches."""
        return self._names

    @property
    def candidates(self) -> CandidateCollection:
        """Eligible occurrences in declared search order, including repeats."""
        return self._candidates

    def where(self, **filters: Any) -> SearchComparison:
        """Filter occurrences as in CandidateCollection.where and recompute the pooled front.

        Keep the original names, search ordinals and repeated positions for saving
        a selection. The detached comparison needs no open project.
        """
        selected = self.candidates.where(**filters)
        # CandidateCollection.where keeps the original objects. Walk the source
        # positions so aliases of the same object retain their separate origins.
        keep = {id(candidate) for candidate in selected}
        positions = [i for i, candidate in enumerate(self.candidates) if id(candidate) in keep]
        result = copy(self)
        result._origins = tuple(self._origins[i] for i in positions)
        result._pairs = tuple(self._pairs[i] for i in positions)
        result._set_population(selected)
        return result

    def pareto(self) -> CandidateCollection:
        """Return the pooled front with exact occurrences and input order intact."""
        return self._front

    def is_pareto(self, chosen: InterfaceCandidate) -> bool:
        """Test pooled membership of one occurrence from the comparison."""
        if not isinstance(chosen, InterfaceCandidate):
            raise TypeError("Supply a loaded candidate occurrence.")
        if chosen.occurrence_id not in self._members:
            raise LookupError("Occurrence absent from this comparison.")
        return chosen.occurrence_id in self._ids

    def to_rows(self) -> list[dict[str, Any]]:
        """Include source search, original rank and local and pooled membership."""
        return [
            dict(row, search=name, pooled_pareto=row["occurrence_id"] in self._ids)
            for row, name in zip(self.candidates.to_rows(), self._labels, strict=True)
        ]

    def write_table(self, path: str | Path) -> None:
        """Write the retained rows to a new CSV file."""
        export(self.to_rows(), path)

    def plot(self, *, ax=None, style=None):
        """Plot all retained observations with a pooled front and source labels."""
        from calm.operations.plotting import plot_sweep

        if not self.candidates:
            if self._excluded:
                raise ValueError("Empty comparison. No retained matches satisfy the filters.")
            raise ValueError(
                "Empty comparison. All requested searches completed with no matches."
            )
        return plot_sweep(
            self.candidates,
            self._front,
            self._pairs,
            [],
            len(self.names),
            ax=ax,
            style=style,
            searches=self._labels, origins=self._origins, empty=self._empty, excluded=self._excluded,
        )


def compare_searches(
    project: SnapshotProject, names: Sequence[str]
) -> SearchComparison:
    if isinstance(names, str) or not isinstance(names, Sequence) or not names:
        raise ValueError("Supply an ordered, nonempty sequence of search names.")
    project.require(*names)
    loaded = {}
    for name in dict.fromkeys(names):
        search = project.load(name)
        _compatible(project, search, next(iter(loaded.values()), search), name)
        loaded[name] = search
    return SearchComparison(project, names, [loaded[name] for name in names])


def _label(hkl):
    if all(0 <= i <= 9 for i in hkl):
        return "".join(map(str, hkl))
    return "(" + ",".join(map(str, hkl)) + ")"


_INDEX = r"(?:[0-9]{3}|\(-?\d+,-?\d+,-?\d+\))"
_PAIR = re.compile(f"{_INDEX}-{_INDEX}")


@dataclass(frozen=True)
class OrientationStudy:
    """A name prefix and optional input constraints. Only individual searches persist."""

    project: SnapshotProject
    name: str
    material_a: Material | Atoms | None
    material_b: Material | Atoms | None
    layers: int | None
    thickness: float | None
    settings: SearchSettings | None
    search_names: Mapping[Pair, str] | None = None

    def __post_init__(self):
        if (
            not isinstance(self.name, str)
            or self.name.strip() != self.name
            or "\x00" in self.name
        ):
            raise ValueError("Use a study name without surrounding whitespace or NUL.")
        if self.search_names is not None:
            from types import MappingProxyType
            from calm.project.storage.store import _validate_name

            names = {_ordered_pairs([key], None, None)[0]: _validate_name(value)
                     for key, value in self.search_names.items()}
            if len(set(names.values())) != len(names) or len(names) != len(self.search_names):
                raise ValueError("Use a distinct saved name for each pair.")
            object.__setattr__(self, "search_names", MappingProxyType(names))
        if self.layers is not None and self.thickness is not None:
            raise ValueError("Choose layers or thickness, not both.")
        if self.layers is not None and exact_integer("layers", self.layers) <= 0:
            raise ValueError("layers must be positive.")
        if self.thickness is not None:
            _thickness_target(self.thickness)
        if self.settings is not None:
            if not isinstance(self.settings, SearchSettings):
                raise TypeError("settings must be SearchSettings.")
            self.settings.validate()

    @property
    def _prefix(self):
        return self.name + "/" if self.name else ""

    def search_name(self, pair: Pair) -> str:
        """Return the stable search name for a signed ordered Miller pair."""
        a, b = pair
        if self.search_names is not None:
            return self.search_names[_surface_miller(a), _surface_miller(b)]
        return (
            self._prefix + _label(_surface_miller(a)) + "-" + _label(_surface_miller(b))
        )

    def _saved(self, names=None):
        saved = {}
        orientations = ({}, {})
        materials = tuple(
            None
            if value is None
            else self.project._closure(_surface_material(value)[0])[1]
            for value in (self.material_a, self.material_b)
        )
        for name in self.project.names() if names is None else names:
            if self.search_names is not None:
                if name not in self.search_names.values():
                    continue
            elif not name.startswith(self._prefix) or not _PAIR.fullmatch(
                name[len(self._prefix) :]
            ):
                continue
            search = self.project.load(name)
            _compatible(self.project, search, next(iter(saved.values()), search), name)
            if _size(search.surface_a) != _size(search.surface_b):
                raise ValueError(f"Incompatible surface preparation for {name}.")
            pair = (_cut(search.surface_a), _cut(search.surface_b))
            if ((self.search_names is not None and pair not in self.search_names)
                    or self.search_name(pair) != name):
                raise ValueError(
                    f"Incompatible surface for {name}. Check the ordered Miller pair."
                )
            if self.settings is not None and search.requested_settings != self.settings:
                raise ValueError(f"Incompatible search bounds for {name}.")
            for side, supplied, surface in zip(
                orientations,
                materials,
                (search.surface_a, search.surface_b),
                strict=True,
            ):
                if (
                    supplied is not None
                    and supplied != self.project._closure(surface.material)[1]
                ):
                    raise ValueError(f"Incompatible material for {name}.")
                layers, thickness, vacuum = _size(surface)
                if (
                    (self.layers is not None and layers != self.layers)
                    or (self.thickness is not None and thickness != self.thickness)
                ):
                    raise ValueError(f"Incompatible surface preparation for {name}.")
                hkl = _cut(surface)
                # The decoded snapshot owns the selected cut. A newer
                # termination policy can interpret the same bulk differently.
                if (
                    self.project._closure(side.setdefault(hkl, surface))[1]
                    != self.project._closure(surface)[1]
                ):
                    raise ValueError(f"Incompatible surface or shift for {name}.")
            saved[pair] = search
        return saved, orientations

    def compare(
        self,
        pairs: Sequence[Pair] | None = None,
        *,
        millers_a: Sequence[Miller] | None = None,
        millers_b: Sequence[Miller] | None = None,
    ) -> SearchComparison:
        """Declare the entire intended scope so a missing pair cannot silently drop out."""
        requested = _ordered_pairs(pairs, millers_a, millers_b)
        names = [self.search_name(pair) for pair in requested]
        self.project.require(*names)
        saved, _ = self._saved(names)
        return SearchComparison(self.project, names, [saved[pair] for pair in requested])

    def _check_prepared(self, prepared, orientations):
        """Validate every supplied slab against its side and saved evidence before matching."""
        content = self.project._inspection_id
        for pair, surfaces in prepared.items():
            if _size(surfaces[0]) != _size(surfaces[1]):
                raise ValueError("Incompatible surface preparation on the two sides.")
            for cut, slab, side, bulk in zip(pair, surfaces, orientations,
                                           (self.material_a, self.material_b), strict=True):
                layers, thickness, _ = _size(slab)
                if ((self.layers is not None and self.layers != layers)
                        or (self.thickness is not None and self.thickness != thickness)):
                    raise ValueError("Incompatible surface preparation.")
                expected = next(iter(side.values()), slab)
                if (_size(expected) != _size(slab) or content(expected.material) != content(slab.material)
                        or (bulk is not None and content(_surface_material(bulk)[0]) != content(slab.material))
                        or content(side.setdefault(cut, slab)) != content(slab)):
                    raise ValueError(f"Incompatible prepared surface or provenance for {cut}.")

    def extend(
        self,
        pairs: Sequence[Pair] | None = None,
        *,
        millers_a: Sequence[Miller] | None = None,
        millers_b: Sequence[Miller] | None = None,
        surface_pairs: Sequence[tuple[Surface, Surface]] | None = None,
        shifts_a: Mapping[Miller, int] | None = None,
        shifts_b: Mapping[Miller, int] | None = None,
    ) -> OrientationSweep:
        """Search only missing pairs. Persist complete empty and nonempty results independently."""
        self.project._store.ensure_writable()
        prepared = None
        if surface_pairs is not None:
            if any(x is not None for x in (pairs, millers_a, millers_b, shifts_a, shifts_b)):
                raise ValueError("Prepared slabs already specify their cuts and shifts.")
            prepared = _prepared_pairs(surface_pairs)
        requested = tuple(prepared) if prepared else _ordered_pairs(pairs, millers_a, millers_b)
        saved, orientations = self._saved()
        if prepared:
            self._check_prepared(prepared, orientations)
        missing = [pair for pair in requested if pair not in saved]
        store = self.project._store
        with store._reader() as conn:
            for pair in missing:
                if store.destination(conn, self.search_name(pair)) is not None:
                    raise ValueError("Study changed. Reopen it before extending.")
        reused = [pair for pair in requested if pair in saved]
        shifts = []
        for i, supplied in enumerate((shifts_a, shifts_b)):
            if supplied is not None and not isinstance(supplied, Mapping):
                raise TypeError(
                    "Supply a mapping from Miller triples to integer shifts."
                )
            choices = {
                hkl: surface.termination_shift
                for hkl, surface in orientations[i].items()
            }
            for key, value in (supplied or {}).items():
                hkl = _surface_miller(key)
                shift = exact_integer("termination_shift", value)
                if not any(pair[i] == hkl for pair in requested):
                    raise ValueError(
                        "Termination shift supplied for an unrequested orientation."
                    )
                if hkl in orientations[i] and "cut_phase" in orientations[i][hkl].generation:
                    raise ValueError(f"An automatic termination shift cannot override the explicit cut for {hkl}.")
                if hkl in choices and choices[hkl] != shift:
                    raise ValueError(f"Incompatible termination shift for {hkl}.")
                choices[hkl] = shift
            shifts.append(
                {pair[i]: choices[pair[i]] for pair in missing if pair[i] in choices}
            )
        outcomes = dict(saved)
        if missing:
            seed = next(iter(saved.values()), None)
            settings = seed.requested_settings if seed is not None else self.settings
            if settings is None:
                raise ValueError("New study requires explicit search settings.")
            if prepared:
                results = _orientation_results(None, None, settings=settings,
                    prepared={pair: prepared[pair] for pair in missing})
            else:
                a, b = self.material_a, self.material_b
                layers, thickness = self.layers, self.thickness
                if seed is not None:
                    a, b = seed.surface_a.material, seed.surface_b.material
                    layers, thickness, vacuum = _size(seed.surface_a)
                    if vacuum:
                        raise ValueError("Use surface_pairs to extend a study of padded cuts.")
                if a is None or b is None:
                    raise ValueError("New study requires both materials, settings and layers or thickness.")
                results = _orientation_results(a, b, pairs=missing, layers=layers, thickness=thickness,
                                               settings=settings, shifts_a=shifts[0], shifts_b=shifts[1],
                                               existing_a=orientations[0], existing_b=orientations[1])
            for pair, result in results:
                outcomes[pair] = result
                if (isinstance(result, InterfaceSearchResult) and result.complete
                        and not result.truncated and result.n_retained == result.n_admitted):
                    self.project.save(result, name=self.search_name(pair))
        return OrientationSweep._from_outcomes(
            {pair: outcomes[pair] for pair in requested}, reused=reused
        )
