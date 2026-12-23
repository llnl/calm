"""Serial search of the Cartesian product of two ordered orientation lists."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import product
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

from ase import Atoms

from calm.bulk.material import Material
from calm.exceptions import UnsupportedOperationError
from calm.slab.oriented._thickness import SlabThicknessLimitError
from calm.slab.oriented.termination_identity import StackingOrderExhausted
from calm.interface.model import CandidateCollection
from calm.interface.results import InterfaceSearchResult
from calm.interface.search import IncompleteSearchError, search_interfaces
from calm.interface.settings import SearchSettings
from calm.slab.surface import (
    AmbiguousSelectionError,
    Surface,
    _surface_material,
    _surface_miller,
    _thickness_target,
    generate_surfaces,
)
from calm.structure.standardization import exact_integer

if TYPE_CHECKING:
    from calm.viz.plot import Plot

Miller = tuple[int, int, int]
Pair = tuple[Miller, Miller]
Selector = Pair | list[Pair] | None


@dataclass(frozen=True)
class _Failure:
    status: str
    message: str


def _indices(values: Sequence[Miller]) -> tuple[Miller, ...]:
    if not isinstance(values, Sequence) or not values:
        raise ValueError(
            "Supply a nonempty ordered sequence of Miller triples per side."
        )
    indices = tuple(_surface_miller(value) for value in values)
    if len(set(indices)) != len(indices):
        raise ValueError("Duplicate Miller triple on one side.")
    return indices


def _prepare(
    material: Material | Atoms,
    indices: tuple[Miller, ...],
    shifts: Mapping[Miller, int] | None,
    layers: int | None,
    thickness: float | None,
    existing: Mapping[Miller, Surface] | None = None,
) -> dict[Miller, Surface | _Failure]:
    if shifts is not None and not isinstance(shifts, Mapping):
        raise TypeError("Supply a mapping from Miller triples to integer shifts.")
    bulk, _ = _surface_material(material)
    choices = (
        {}
        if shifts is None
        else {
            _surface_miller(k): exact_integer("termination_shift", v)
            for k, v in shifts.items()
        }
    )
    if choices.keys() - set(indices):
        raise ValueError("Termination shift supplied for an unrequested orientation.")
    prepared = {}
    for hkl in indices:
        if existing is not None and hkl in existing:
            prepared[hkl] = existing[hkl]
            continue
        try:
            surfaces = generate_surfaces(
                bulk, miller=hkl, layers=layers, thickness=thickness
            )
        except (SlabThicknessLimitError, StackingOrderExhausted, UnsupportedOperationError) as exc:
            prepared[hkl] = _Failure("failed", f"{type(exc).__name__}: {exc}")
            continue
        try:
            prepared[hkl] = surfaces.one(termination_shift=choices.get(hkl))
        except AmbiguousSelectionError as exc:
            prepared[hkl] = _Failure("ambiguous", str(exc))
        except LookupError as exc:
            prepared[hkl] = _Failure("failed", f"{type(exc).__name__}: {exc}")
    return prepared


class OrientationSweep:
    """Ordered pair outcomes from search_orientations. Inspect to_rows() before pooling."""

    __slots__ = ("_outcomes", "_reused")

    def __init__(self) -> None:
        raise TypeError("Use search_orientations() to create an OrientationSweep.")

    @classmethod
    def _from_outcomes(
        cls, outcomes: Mapping[Pair, InterfaceSearchResult | _Failure], *, reused=()
    ) -> OrientationSweep:
        result = object.__new__(cls)
        result._reused = tuple(reused)
        result._outcomes = MappingProxyType(dict(outcomes))
        return result

    @property
    def reused_pairs(self) -> tuple[Pair, ...]:
        """Requested pairs recovered from saved searches without enumeration."""
        return self._reused

    def summary(self) -> str:
        """Count fully retained, unresolved and reused ordered pairs."""
        rows = self.to_rows()
        complete = sum(row["status"] in ("complete", "empty") for row in rows)
        return (f"{complete}/{len(rows)} complete (including empty), "
                f"{len(rows) - complete} unresolved, {len(self.reused_pairs)} reused")

    @property
    def searches(self) -> Mapping[Pair, InterfaceSearchResult]:
        """Completed searches keyed by requested (A, B), including empty and capped results."""
        return MappingProxyType(
            {
                pair: result
                for pair, result in self._outcomes.items()
                if isinstance(result, InterfaceSearchResult)
            }
        )

    def to_rows(self) -> list[dict[str, Any]]:
        """Return detached pair records. Unknown counts are None, never inferred zeros."""
        rows = []
        for pair, result in self._outcomes.items():
            if isinstance(result, _Failure):
                status, error = result.status, result.message
                admitted = retained = None
            else:
                admitted, retained = result.n_admitted, result.n_retained
                status = "complete" if admitted else "empty"
                if not result.complete:
                    status = "incomplete"
                elif result.truncated or retained != admitted:
                    status = "truncated"
                error = None
            rows.append(
                dict(
                    pair=pair,
                    status=status,
                    error=error,
                    n_admitted=admitted,
                    n_retained=retained,
                )
            )
        return rows

    def _select(self, pairs: Selector) -> tuple[Pair, ...]:
        if pairs is None:
            return tuple(self._outcomes)
        requested = pairs if isinstance(pairs, list) else [pairs]
        if not requested:
            raise ValueError("Supply at least one pair or omit pairs for all.")
        selected = []
        for pair in requested:
            if not isinstance(pair, tuple) or len(pair) != 2:
                raise TypeError("Each pair must be a tuple of two Miller triples.")
            key = (_surface_miller(pair[0]), _surface_miller(pair[1]))
            if key not in self._outcomes:
                raise KeyError(f"Pair absent from sweep: {key}")
            selected.append(key)
        if len(set(selected)) != len(selected):
            raise ValueError("Duplicate pair selector.")
        return tuple(selected)

    def _partial(self, selected: tuple[Pair, ...]) -> dict[Pair, str]:
        partial = {}
        for pair in selected:
            result = self._outcomes[pair]
            if isinstance(result, _Failure):
                partial[pair] = result.status
            elif not result.complete:
                partial[pair] = "incomplete"
            elif result.truncated or result.n_retained != result.n_admitted:
                partial[pair] = "truncated"
        return partial

    def require_complete(self) -> OrientationSweep:
        """Return this sweep if all pairs finished with full retention. Empty pairs count."""
        partial = self._partial(tuple(self._outcomes))
        if partial:
            raise self._partial_error(partial)
        return self

    def candidates(self, pairs: Selector = None) -> CandidateCollection:
        """Pool candidates from fully retained orientation searches.

        Parameters
        ----------
        pairs : tuple or list of tuple or None, optional
            One ordered (A, B) pair of signed Miller triples, a nonempty list
            of distinct pairs, or None to use the full sweep in its own order.

        Returns
        -------
        CandidateCollection
            Candidates in selector and original search order. Completed empty
            searches contribute zero rows. Filter this collection before
            computing a front with scope="collection".

        Raises
        ------
        KeyError
            A pair is absent from the sweep.
        UnsupportedOperationError
            A selected search failed, is incomplete, or has truncated results.
        """
        selected = self._select(pairs)
        partial = self._partial(selected)
        if partial:
            raise self._partial_error(partial)
        searches = self.searches
        return CandidateCollection(candidate for pair in selected for candidate in searches[pair])

    def __repr__(self) -> str:
        return f"OrientationSweep({self.summary()})"

    def _pool(self, pairs: Selector):
        selected = self._select(pairs)
        labels = []
        candidates = []
        for pair in selected:
            result = self._outcomes[pair]
            if isinstance(result, InterfaceSearchResult):
                labels.extend([pair] * result.n_retained)
                candidates.extend(result)
        return CandidateCollection(candidates), labels, self._partial(selected), len(selected)

    def _partial_error(self, partial: dict[Pair, str]) -> UnsupportedOperationError:
        """Report the first affected pair in selector order and keep all details in to_rows()."""
        pair, status = next(iter(partial.items()))
        result = self._outcomes[pair]
        if isinstance(result, InterfaceSearchResult) and status == "incomplete":
            detail = "Enumeration did not finish. Inspect the search diagnostic."
        elif isinstance(result, InterfaceSearchResult):
            required = max(
                self._outcomes[key].n_admitted
                for key, reason in partial.items() if reason == "truncated"
            )
            detail = (
                f"Retained {result.n_retained} of {result.n_admitted} admitted matches. "
                f"Set max_candidates to at least {required} to retain all admitted matches "
                "in the selected searches."
            )
        elif status == "ambiguous":
            detail = "Inspect the terminations and select a shift with shifts_a or shifts_b."
        elif status == "incomplete":
            detail = "Check the enumeration diagnostic in sweep.to_rows() before changing the bounds."
        else:
            detail = "Check the error for this pair in sweep.to_rows()."
        message = f"Partial population. A {pair[0]} / B {pair[1]} is {status}. {detail}"
        if len(partial) > 1:
            message += f" See sweep.to_rows() for all {len(partial)} affected pairs."
        return UnsupportedOperationError(message)

    def pareto(self, pairs: Selector = None) -> CandidateCollection:
        """Return exact nondominated occurrences. Refuse a partial selected population."""
        return self.candidates(pairs).pareto(scope="collection")

    def plot(
        self, pairs: Selector = None, *, ax: Any = None, style: Any = None
    ) -> Plot:
        """Plot all selected retained occurrences and circle their pooled size–d_cell front.

        Pass one ordered pair, a list of pairs in display order, or omit for all.
        Partial scopes are labelled. No retained observations raises ValueError.
        """
        from calm.operations.plotting import plot_sweep

        candidates, labels, partial, count = self._pool(pairs)
        if not candidates:
            if partial:
                raise self._partial_error(partial)
            raise ValueError("Empty search: no matches within the selected bounds. Inspect sweep.to_rows().")
        front = candidates.pareto(scope="collection")
        return plot_sweep(candidates, front, labels, list(partial.values()), count, ax=ax, style=style)


def _ordered_pairs(pairs, millers_a, millers_b) -> tuple[Pair, ...]:
    if pairs is None:
        return tuple(product(_indices(millers_a), _indices(millers_b)))
    if millers_a is not None or millers_b is not None:
        raise ValueError("Choose explicit pairs or two Miller lists.")
    if not isinstance(pairs, Sequence) or not pairs:
        raise ValueError("Supply a nonempty ordered sequence of pairs.")
    result = tuple((_surface_miller(a), _surface_miller(b)) for a, b in pairs)
    if len(set(result)) != len(result):
        raise ValueError("Duplicate Miller pair.")
    return result


def _prepared_pairs(surface_pairs):
    """Resolve ordered cuts without rebuilding slabs or losing the requested basis."""
    if not isinstance(surface_pairs, Sequence) or not surface_pairs:
        raise ValueError("Supply a nonempty sequence of prepared surface pairs.")
    prepared = {}
    sides = ({}, {})
    for a, b in surface_pairs:
        if not isinstance(a, Surface) or not isinstance(b, Surface):
            raise TypeError("Each prepared pair must contain two Surface objects.")
        pair = tuple(tuple(s.generation.get("requested_miller", s.miller)) for s in (a, b))
        if pair in prepared:
            raise ValueError("Duplicate prepared Miller pair.")
        for side, cut, slab in zip(sides, pair, (a, b), strict=True):
            if side and slab.material.scientific_id != next(iter(side.values())).material.scientific_id:
                raise ValueError("Incompatible ordered materials in prepared surface pairs.")
            if side.setdefault(cut, slab).scientific_id != slab.scientific_id:
                raise ValueError("Incompatible surfaces for one cut. Choose a single termination and size.")
        prepared[pair] = (a, b)
    return prepared


def search_orientations(
    material_a: Material | Atoms | None = None,
    material_b: Material | Atoms | None = None,
    *,
    millers_a: Sequence[Miller] | None = None,
    millers_b: Sequence[Miller] | None = None,
    pairs: Sequence[Pair] | None = None,
    surface_pairs: Sequence[tuple[Surface, Surface]] | None = None,
    settings: SearchSettings,
    layers: int | None = None,
    thickness: float | None = None,
    shifts_a: Mapping[Miller, int] | None = None,
    shifts_b: Mapping[Miller, int] | None = None,
) -> OrientationSweep:
    """Search A-top against B-bottom for each signed conventional Miller pair.

    Pass surface_pairs alone with settings to retain exact prepared cuts,
    including their termination shifts and vacuum. For bulk inputs,
    supply either two ordered lists or an explicit sequence of (A, B) pairs.
    Use one shared count of stacking repeats or minimum atom span in Å.
    Optional shift maps select one termination per orientation. Unspecified
    orientations must have a unique termination. B varies fastest. Each
    search uses the same bounds independently. Inspect to_rows() for errors.
    """
    if surface_pairs is not None:
        if any(x is not None for x in (material_a, material_b, millers_a, millers_b, pairs,
                                        layers, thickness, shifts_a, shifts_b)):
            raise ValueError("Supply only surface_pairs and settings for prepared slabs.")
        prepared = _prepared_pairs(surface_pairs)
    else:
        prepared = None
    results = _orientation_results(material_a, material_b, settings=settings, prepared=prepared,
                                   pairs=pairs, millers_a=millers_a, millers_b=millers_b,
                                   layers=layers, thickness=thickness, shifts_a=shifts_a, shifts_b=shifts_b)
    return OrientationSweep._from_outcomes(dict(results))


def _orientation_results(material_a, material_b, *, settings, prepared=None, pairs=None,
                         millers_a=None, millers_b=None, layers=None, thickness=None,
                         shifts_a=None, shifts_b=None, existing_a=None, existing_b=None):
    """Yield each outcome before the next matcher call so a project can commit it."""
    if not isinstance(settings, SearchSettings):
        raise TypeError("settings must be SearchSettings.")
    settings.validate()
    if prepared is not None:
        yield from _match_pairs(prepared.items(), settings)
        return
    if (layers is None) == (thickness is None):
        raise ValueError("Supply exactly one of layers or thickness.")
    if layers is not None:
        if exact_integer("layers", layers) <= 0:
            raise ValueError("layers must be positive.")
    else:
        _thickness_target(thickness)
    requested = _ordered_pairs(pairs, millers_a, millers_b)
    a = tuple(dict.fromkeys(pair[0] for pair in requested))
    b = tuple(dict.fromkeys(pair[1] for pair in requested))
    left = _prepare(material_a, a, shifts_a, layers, thickness, existing_a)
    right = _prepare(material_b, b, shifts_b, layers, thickness, existing_b)
    yield from _match_pairs(((pair, (left[pair[0]], right[pair[1]])) for pair in requested), settings)


def _match_pairs(items, settings):
    for pair, (top, bottom) in items:
        if isinstance(top, _Failure) or isinstance(bottom, _Failure):
            errors = [
                (side, item)
                for side, item in (("A", top), ("B", bottom))
                if isinstance(item, _Failure)
            ]
            yield pair, _Failure(
                errors[0][1].status,
                " / ".join(f"{side}: {error.message}" for side, error in errors),
            )
            continue
        try:
            yield pair, search_interfaces(top, bottom, settings=settings)
        except IncompleteSearchError as exc:
            yield pair, _Failure("incomplete", f"{exc} ({exc.diagnostic})")
        except UnsupportedOperationError as exc:
            yield pair, _Failure("failed", f"{type(exc).__name__}: {exc}")
