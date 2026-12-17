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
    ):
        """Plot these observations with calm.plot. Use ax for existing axes.

        The returned view exposes the figure, axes and ordered observations.
        Set full=True to draw every point in a large population.
        """
        from calm.viz.plot import plot

        return plot(self, kind, x=x, y=y, ax=ax, style=style, full=full)
