"""Selection in observation space, independent of the Matplotlib artists."""

from __future__ import annotations

from typing import Any
from weakref import WeakSet

import numpy as np


def _coordinates(values, size):
    result = np.asarray(values, dtype=float)
    if result.shape != (size,) or not np.isfinite(result).all():
        raise ValueError(f"Supply {size} finite coordinates.")
    return result


def _identity(source, row):
    if hasattr(source, "exact_id"):
        return (source._scope[0], source.exact_id(), source._search_id, source.search, source.ordinal)
    return row["search"], row["occurrence_id"]


def _polygon_mask(points, vertices):
    """Even-odd rule with inclusive edges. Only visit points inside the bounds."""
    polygon = np.asarray(vertices, dtype=float)
    if (
        polygon.ndim != 2
        or polygon.shape[1] != 2
        or len(polygon) < 3
        or not np.isfinite(polygon).all()
    ):
        raise ValueError("Use at least three finite x, y vertices.")
    indices = np.flatnonzero(
        ((points >= polygon.min(0)) & (points <= polygon.max(0))).all(1)
    )
    x, y = points[indices].T
    inside = np.zeros(len(indices), dtype=bool)
    boundary = inside.copy()
    a, b = polygon[-1]
    for c, d in polygon:
        left = (x - a) * (d - b)
        right = (y - b) * (c - a)
        cross = left - right
        # Bound roundoff of the two products for points on sloping edges.
        error = 4 * np.finfo(float).eps * (np.abs(left) + np.abs(right))
        boundary |= (
            (np.abs(cross) <= error)
            & (min(a, c) <= x)
            & (x <= max(a, c))
            & (min(b, d) <= y)
            & (y <= max(b, d))
        )
        inside ^= ((b > y) != (d > y)) & ((cross < 0) if d > b else (cross > 0))
        a, b = c, d
    return indices[inside | boundary]


class Interactive:
    """Explore candidate plots in full-resolution data coordinates."""

    def _init_selection(self):
        self._linked = WeakSet([self])
        self._indices = ()
        self._selected_array = np.empty(0, dtype=int)
        self._highlight = self._selector = self._tooltip = self._table_ax = None
        self._callbacks = []
        self._pixels = None
        self._ties = {}
        if self.kind in ("pareto", "orientation_sweep"):
            for i, row in enumerate(self.rows):
                key = row["n_atoms_estimate"], row["pareto_d_cell_key"]
                bucket = self._ties.setdefault(key, {})
                # Do not count repeated representations of one occurrence.
                bucket.setdefault(row["occurrence_id"], i)

    def _require_candidates(self):
        if (
            not self.rows
            or self.kind in ("strain", "mismatch")
            or "occurrence_id" not in self.rows[0]
        ):
            raise ValueError(
                "Choose a candidate point view such as tradeoff or pareto for selection."
            )

    @property
    def selected_indices(self) -> tuple[int, ...]:
        """Zero-based positions in the original population."""
        return self._indices

    @property
    def selected(self) -> tuple[Any, ...]:
        """Exact candidates or project entries, including repeated positions."""
        return tuple(self.data.sources[i] for i in self._indices)

    @property
    def table(self) -> tuple[dict, ...]:
        """Selected observations in source order with their zero-based positions."""
        return tuple(dict(self.rows[i], position=i) for i in self._indices)

    def link(self, *views):
        """Synchronize views of the same ordered occurrences. Use this view's selection."""
        self._require_candidates()
        linked = set(self._linked)
        for view in views:
            view._require_candidates()
            if view.population != self.population or any(
                _identity(a, r) != _identity(b, s)
                for a, r, b, s in zip(
                    self.data.origins or self.data.sources,
                    self.rows,
                    view.data.origins or view.data.sources,
                    view.rows,
                    strict=True,
                )
            ):
                raise ValueError(
                    "Linked plots require the same ordered candidate occurrences."
                )
            linked.update(view._linked)
        group = WeakSet(linked)
        for view in linked:
            view._linked = group
        self._select(self._indices)
        return self

    def select_point(self, x: float, y: float):
        """Select every occurrence at exactly (x, y), including coincidences."""
        point = _coordinates((x, y), 2)
        return self._select(np.flatnonzero((self.points == point).all(axis=1)))

    def select_rectangle(self, x0: float, y0: float, x1: float, y1: float):
        """Select the closed rectangle with the indicated opposing corners."""
        x0, y0, x1, y1 = _coordinates((x0, y0, x1, y1), 4)
        x, y = self.points.T
        return self._select(
            np.flatnonzero(
                (min(x0, x1) <= x)
                & (x <= max(x0, x1))
                & (min(y0, y1) <= y)
                & (y <= max(y0, y1))
            )
        )

    def select_lasso(self, vertices):
        """Select inside or on a polygon supplied as (N, 2) data coordinates."""
        return self._select(_polygon_mask(self.points, vertices))

    def clear_selection(self):
        """Clear the selection across all linked views."""
        self._select(())

    def save_selection(self, project, name: str):
        """Save the selected positions as an ordered project selection.

        Parameters
        ----------
        project : SnapshotProject
            Open, writable project that owns the plotted comparison, inventory
            or selection.
        name : str
            Name for the saved selection.

        Returns
        -------
        Selection
            Exact candidate positions in selection order, including repeated
            search aliases. No matching calculations are run.
        """
        if self._indices and self.data.origins:
            return project.create_selection(name, [self.data.origins[i] for i in self._indices])
        if not self._indices or not hasattr(self.data.sources[0], "exact_id"):
            raise ValueError("Select points in a project candidate view first.")
        return project.create_selection(name, self.selected)

    def _select(self, positions):
        self._require_candidates()
        indices = tuple(map(int, positions))
        chosen = np.asarray(indices, dtype=int)
        for view in self._linked:
            view._indices = indices
            view._selected_array = chosen
            view._redraw_selection()
        return self.selected

    def _update_highlight(self):
        if self._highlight is None:
            return
        indices = self._selected_array
        if len(indices) > 4000:
            x0, x1 = sorted(self.axes.get_xlim())
            y0, y1 = sorted(self.axes.get_ylim())
            x, y = self.points[indices].T
            indices = indices[(x >= x0) & (x <= x1) & (y >= y0) & (y <= y1)]
            if len(indices) > 4000:
                indices = indices[np.linspace(0, len(indices) - 1, 4000, dtype=int)]
        self._highlight.set_data(*self.points[indices].T)

    def _redraw_selection(self):
        if self._indices and self._highlight is None:
            (self._highlight,) = self.axes.plot(
                [],
                [],
                "o",
                ms=9,
                mfc="none",
                mec="#ac2658",
                mew=1.6,
                zorder=6,
                scalex=False,
                scaley=False,
            )
        self._update_highlight()
        if self._table_ax is not None:
            ax = self._table_ax
            ax.clear()
            ax.set_axis_off()
            ax.set_title(f"{len(self._indices):,} selected · first 10")
            if self._indices:
                columns = ("rank", "n_atoms_estimate", "strain", "d_cell")
                ax.table(
                    cellText=[
                        [i] + [f"{self.rows[i][k]:.6g}" for k in columns]
                        for i in self._indices[:10]
                    ],
                    colLabels=["Position", "Rank", "Atoms", "Strain", "d_cell"],
                    loc="center",
                )
        if self._highlight is not None or self._table_ax is not None:
            self.figure.canvas.draw_idle()

    def _nearest(self, event):
        if event.inaxes is not self.axes:
            return None
        if self.kind == "orientations":
            cell = np.floor(np.array([event.xdata, event.ydata]) + 0.5)
            matches = np.flatnonzero((self.points == cell).all(axis=1))
            return matches[0] if len(matches) else None
        bounds = tuple(self.axes.bbox.bounds)
        if self._pixels is None or self._bounds != bounds:
            self._bounds = bounds
            self._pixels = self.axes.transData.transform(self.points)
        pixels = self._pixels
        x0, y0, x1, y1 = self.axes.bbox.extents
        x, y = pixels.T
        mask = (x >= x0) & (x <= x1) & (y >= y0) & (y <= y1)
        distances = np.where(mask, (x - event.x) ** 2 + (y - event.y) ** 2, np.inf)
        i = distances.argmin()
        return i if distances[i] <= 8**2 else None

    def _canvas_hits(self, index):
        """Group Pareto clicks by exact comparison keys, never by pixel radius."""
        if self.kind in ("pareto", "orientation_sweep"):
            row = self.rows[index]
            key = row["n_atoms_estimate"], row["pareto_d_cell_key"]
            return tuple(self._ties[key].values())
        return np.flatnonzero((self.points == self.points[index]).all(axis=1))

    def _hover(self, event):
        artist = self._tooltip
        i = self._nearest(event)
        if self._hover_index == i:
            return
        self._hover_index = i
        if i is None:
            if not artist.get_visible():
                return
            artist.set_visible(False)
        else:
            point = self.points[i]
            count = len(self._canvas_hits(i))
            row = self.rows[i]
            artist.xy = point
            if self.kind in ("pareto", "orientation_sweep") and count > 1:
                artist.set_text(
                    f"{count} here · click to inspect all\n"
                    f"{row['n_atoms_estimate']} atoms · mismatch {row['d_cell']:.6g}"
                )
            else:
                artist.set_text(
                    f"Position {i} · rank {row['rank']} · {count} here\n"
                    f"{row['n_atoms_estimate']} atoms · strain {row['strain']:.5g}"
                )
            artist.set_visible(True)
        self.figure.canvas.draw_idle()

    def _click(self, event):
        if event.button == 1 and not self.axes.get_navigate_mode():
            index = self._nearest(event)
            if index is not None:
                self._select(self._canvas_hits(index))

    def _zoom(self, event):
        if event.inaxes is self.axes:
            for center, limits, setter in (
                (event.xdata, self.axes.get_xlim(), self.axes.set_xlim),
                (event.ydata, self.axes.get_ylim(), self.axes.set_ylim),
            ):
                setter(center + (np.array(limits) - center) * 1.25 ** (-event.step))
            self.figure.canvas.draw_idle()

    def enable_selection(self, mode: str = "point", *, table_ax=None):
        """Attach hover, wheel zoom and point, rectangle or lasso controls.

        Mouse picks on a Pareto view include every distinct occurrence
        at the atom count and canonical mismatch key. Scripted select_point
        still compares raw coordinates exactly.
        Keep this view alive while interacting. Optionally supply a separate
        empty axes on the same figure for the first ten selected rows.
        """
        from matplotlib.widgets import RectangleSelector, LassoSelector

        self._require_candidates()
        if mode not in ("point", "rectangle", "lasso"):
            raise ValueError("Choose point, rectangle or lasso.")
        if table_ax is not None and (
            table_ax is self.axes or table_ax.figure is not self.figure
        ):
            raise ValueError("Use separate table axes on this figure.")
        if table_ax is None:
            table_ax = self._table_ax
        self.disconnect()
        self._hover_index = None
        self._table_ax = table_ax
        self._tooltip = self.axes.annotate(
            "",
            (0, 0),
            xytext=(10, 10),
            textcoords="offset points",
            bbox=dict(facecolor="white", alpha=0.92),
            fontsize=9,
            visible=False,
            zorder=8,
        )
        connect = self.figure.canvas.mpl_connect
        self._callbacks = [
            connect("motion_notify_event", self._hover),
            connect("scroll_event", self._zoom),
        ]
        if mode == "point":
            self._callbacks.append(connect("button_press_event", self._click))
        elif mode == "rectangle":
            self._selector = RectangleSelector(
                self.axes,
                lambda a, b: self.select_rectangle(a.xdata, a.ydata, b.xdata, b.ydata),
                button=[1],
            )
        else:
            self._selector = LassoSelector(self.axes, self.select_lasso, button=[1])
        self._redraw_selection()
        return self

    def disconnect(self):
        """Detach the mouse controls, keeping the selected positions."""
        for key in self._callbacks:
            self.figure.canvas.mpl_disconnect(key)
        self._callbacks.clear()
        if self._selector is not None:
            self._selector.disconnect_events()
            for artist in self._selector.artists:
                artist.remove()
            self._selector = None
        if self._tooltip is not None:
            self._tooltip.remove()
            self._tooltip = None
        if self._table_ax is not None:
            self._table_ax.clear()
            self._table_ax.set_axis_off()
            self._table_ax = None
