"""Lazy plotting method shared by scientific objects and project views."""

from __future__ import annotations

from typing import Any


class Plottable:
    __slots__ = ()

    def plot(
        self,
        kind: str | None = None,
        *,
        x: str | None = None,
        y: str | None = None,
        ax: Any = None,
        style: Any = None,
        full: bool = False,
        scope: str | None = None,
    ):
        """Plot these observations with calm.plot. Use ax for existing axes.

        The returned view exposes the figure, axes and ordered observations.
        Pareto plots use stored search flags unless scope="collection"
        requests a fresh comparison on exactly the supplied occurrences.
        Set full=True to draw every point in a large population.
        """
        from calm.viz.plot import plot

        return plot(self, kind, x=x, y=y, ax=ax, style=style, full=full, scope=scope)


def plot_sweep(candidates, front, labels, partial, count, *, ax, style, searches=None, origins=(), empty=(), excluded=()):
    """Load the common orientation plot renderer only when a view requests it."""
    from calm.viz.plot import plot_sweep as render

    return render(candidates, front, labels, partial, count, ax=ax, style=style, searches=searches,
                  origins=origins, empty=empty, excluded=excluded)
