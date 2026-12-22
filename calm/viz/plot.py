"""Shared Matplotlib plots of already evaluated CALM observations."""

from __future__ import annotations

from contextlib import nullcontext
from math import ceil, sqrt
from typing import Any

import numpy as np

from calm.viz.interaction import Interactive
from calm.viz.observations import Observations, observations

_COLORS = ("#176b87", "#c55b26", "#3b8060", "#74539e", "#8a6322", "#a34262")
_CATEGORICAL = {
    "face_a",
    "face_b",
    "miller_a",
    "miller_b",
    "termination",
    "system",
}


def _legend_columns(groups):
    # Include the front key and allow more rows as the number of columns grows.
    return ceil(sqrt((groups + 1) / 16))


def _axis(data, key):
    values = [row.get(key) for row in data.rows]
    if key in _CATEGORICAL:
        codes = {}
        coords = np.array(
            [codes.setdefault(str(v), len(codes)) for v in values], dtype=float
        )
        return coords, tuple(codes)
    return np.asarray(values, dtype=float), ()


def _label(data, key):
    name = data.labels.get(key, key.replace("_", " ").capitalize())
    if key == "n_atoms_estimate":
        return name
    unit = data.units.get(key)
    return f"{name} ({unit})" if unit else name


class Plot(Interactive):
    """A figure and axes with their source observations in supplied order."""

    def __init__(self, data: Observations, axes, full):
        self.figure = axes.figure
        self.axes = axes
        self.data = data
        self.rows = data.rows
        self.population = len(data.rows)
        self.units = dict(data.units)
        self.kind = data.kind
        self.groups = tuple(dict.fromkeys(r.get("group", "") for r in self.rows))
        x, self._xticks = _axis(data, data.x)
        y, self._yticks = _axis(data, data.y)
        self.points = np.column_stack((x, y))
        finite = np.isfinite(x) & np.isfinite(y)
        if data.kind == "registry":
            finite &= np.isfinite(
                np.asarray([row.get("density") for row in self.rows], dtype=float)
            )
        self.missing = tuple(map(int, np.flatnonzero(~finite)))
        self.points[~finite] = np.nan
        self.points.setflags(write=False)
        self._init_selection()
        self._samples = []
        self.displayed = self.population - len(self.missing)
        self._draw(full)
        if self._samples:
            axes.update_datalim(self.points)
            axes.autoscale_view()
            self._notice = axes.text(
                0.99,
                0.01,
                "",
                ha="right",
                va="bottom",
                transform=axes.transAxes,
                fontsize=9,
                bbox=dict(facecolor="white", alpha=0.9, edgecolor="none"),
            )
            self._resample(axes)
        for event in ("xlim_changed", "ylim_changed"):
            axes.callbacks.connect(event, self._resample)

    def _resample(self, axes):
        self._pixels = None
        self._update_highlight()
        if not self._samples:
            return
        x, y = self.points.T
        x0, x1 = sorted(axes.get_xlim())
        y0, y1 = sorted(axes.get_ylim())
        visible = (x >= x0) & (x <= x1) & (y >= y0) & (y <= y1)
        count = 0
        for artist, indices, limit in self._samples:
            subset = indices[visible[indices]]
            if len(subset) > limit:
                subset = subset[np.linspace(0, len(subset) - 1, limit, dtype=int)]
            artist.set_offsets(self.points[subset])
            count += len(subset)
        self.displayed = count
        total = int(visible.sum())
        self._notice.set_text(
            f"Showing {count:,} of {total:,} visible points" if count < total else ""
        )

    def export(self, path, *, full: bool = True, metadata: str | None = None):
        """Export a clean full-population figure, or this exact view with full=False."""
        import matplotlib.pyplot as plt

        from calm.operations.export import export

        if not full:
            return export(self.figure, path, metadata=metadata)
        figure, axes = plt.subplots(
            figsize=self.figure.get_size_inches(), layout="constrained"
        )
        try:
            Plot(self.data, axes, True)
            return export(figure, path, metadata=metadata)
        finally:
            plt.close(figure)

    def __iter__(self):
        yield self.figure
        yield self.axes

    def __repr__(self):
        return f"Plot({self.kind!r}, population={self.population}, missing={len(self.missing)})"

    def _draw(self, full):
        data = self.data
        ax = self.axes
        x, y = self.points.T
        kind = self.kind
        ax.set_title(data.title, loc="left", pad=12, weight="bold")
        if kind in ("pareto", "orientation_sweep"):
            ax.set_xlabel("Atom count")
            ax.set_ylabel("Cell mismatch d_cell (dimensionless)")
            if not self.rows:
                ax.text(
                    0.5,
                    0.5,
                    data.note,
                    ha="center",
                    transform=ax.transAxes,
                )
                return
        else:
            ax.set_xlabel(_label(data, data.x))
            ax.set_ylabel(_label(data, data.y))
        if self._xticks:
            ax.set_xticks(
                range(len(self._xticks)), self._xticks, rotation=25, ha="right"
            )
        if self._yticks:
            ax.set_yticks(range(len(self._yticks)), self._yticks)
        ax.spines[["top", "right"]].set_visible(False)
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#94a3b8", alpha=0.25)
        if kind == "provenance":
            self._provenance()
            return
        if kind == "registry":
            z = [
                r["density"] if r["density"] is not None else np.nan for r in self.rows
            ]
            artist = ax.scatter(
                x, y, c=z, cmap="viridis_r", edgecolors="white", linewidths=0.35
            )
            self.figure.colorbar(
                artist, ax=ax, label=_label(data, "density"), shrink=0.82
            )
            ax.set(xlim=(-0.03, 1.03), ylim=(-0.03, 1.03), aspect="equal")
        elif kind == "orientations":
            counts = np.zeros((len(self._yticks), len(self._xticks)), dtype=int)
            np.add.at(counts, (y.astype(int), x.astype(int)), 1)
            ax.grid(False)
            image = ax.imshow(
                counts,
                cmap="Blues",
                origin="lower",
                vmin=0,
                aspect="auto",
                interpolation="nearest",
            )
            self.figure.colorbar(image, ax=ax, label="Candidate occurrences")
            if counts.size <= 100:
                for i, j in np.ndindex(counts.shape):
                    ax.text(
                        j,
                        i,
                        str(counts[i, j]),
                        ha="center",
                        va="center",
                        color="white"
                        if counts[i, j] > counts.max() * 0.65
                        else "#243552",
                    )
        elif kind in ("partition", "convergence", "registry_history"):
            ax.plot(x, y, "o-", ms=4, color=_COLORS[0], label="Current")
            if kind == "registry_history":
                ax.plot(
                    x,
                    [row["best"] for row in self.rows],
                    lw=1.6,
                    color=_COLORS[1],
                    label="Best sampled",
                )
                ax.legend(frameon=False)
        else:
            self._grouped(full)
        if self.missing:
            ax.text(
                0.01,
                0.98,
                f"{len(self.missing)} missing of {self.population}",
                va="top",
                transform=ax.transAxes,
                bbox=dict(facecolor="white", alpha=0.9, edgecolor="none"),
                fontsize=9,
            )

    def _grouped(self, full):
        ax = self.axes
        x, y = self.points.T
        groups = [r.get("group", "") for r in self.rows]
        if self.kind == "pareto" and len(self.groups) == 1:
            groups = ["Candidates"] * len(self.rows)
        positions = {}
        for i, group in enumerate(groups):
            positions.setdefault(group, []).append(i)
        if self.kind == "structure":
            ax.set_aspect("equal", adjustable="datalim")
            ax.margins(0.18)
        hist = self.kind in ("mismatch", "strain")
        if hist:
            ax.set_ylabel("Candidate occurrences")
            bins = np.histogram_bin_edges(x[np.isfinite(x)], bins="auto")
        adaptive = (
            not full
            and not hist
            and self.population > 4_000
            and "occurrence_id" in self.rows[0]
        )
        for j, (label, indices) in enumerate(positions.items()):
            color = _COLORS[j % len(_COLORS)]
            marker = {}
            if self.kind in ("orientation_sweep", "pareto"):
                markers = "os^DvP"
                marker = {"marker": markers[j % len(markers)]}
                color = _COLORS[(j + j // len(markers)) % len(_COLORS)]
            if hist:
                ax.hist(
                    x[indices],
                    bins=bins,
                    histtype="stepfilled",
                    color=color,
                    alpha=0.55,
                    label=label,
                )
            else:
                artist = ax.scatter(
                    [] if adaptive else x[indices],
                    [] if adaptive else y[indices],
                    color=color,
                    **marker,
                    s=105 if self.kind == "structure" else 30,
                    alpha=0.88,
                    edgecolors="white",
                    linewidth=0.35,
                    label=label,
                    zorder=2,
                )
                if adaptive:
                    limit = max(2, 4000 * len(indices) // self.population)
                    self._samples.append((artist, np.asarray(indices), limit))
        if self.kind in ("pareto", "orientation_sweep"):
            self._draw_front()
        if self.kind == "orientation_sweep":
            ax.legend(
                frameon=False,
                fontsize="small",
                loc="upper left",
                bbox_to_anchor=(1, 1),
                title="A / B",
                ncols=_legend_columns(len(positions)),
            )
        elif len(positions) > 1 or self.kind in (
            "pareto",
            "structure",
            "energy",
        ):
            ax.legend(frameon=False, fontsize="small", loc="best")

    def _draw_front(self):
        # Reduce only the line geometry. Keep every raw observation selectable.
        vertices = {}
        members = 0
        for row in self.rows:
            if row["in_front"]:
                members += 1
                key = row["n_atoms_estimate"], row["pareto_d_cell_key"]
                vertices[key] = min(vertices.get(key, np.inf), row["d_cell"])
        if not vertices:
            return
        ordered = sorted(vertices)
        label = (
            f"Pooled front ({members})"
            if self.kind == "orientation_sweep"
            else "Pareto front"
        )
        self.axes.plot(
            [key[0] for key in ordered],
            [vertices[key] for key in ordered],
            "o-",
            color="#172d4a",
            ms=8,
            mfc="none",
            mew=1.6,
            lw=1.7,
            label=label,
            gid="calm-front",
            zorder=3,
        )

    def _provenance(self):
        ax = self.axes
        positions = {r["content_id"]: (r["layer"], r["position"]) for r in self.rows}
        for row in self.rows:
            x, y = positions[row["content_id"]]
            for origin in row["context"]:
                ax.annotate(
                    "",
                    xy=(x, y),
                    xytext=positions[origin],
                    arrowprops=dict(
                        arrowstyle="->",
                        shrinkA=10,
                        shrinkB=10,
                        linestyle="dashed",
                        color=_COLORS[1],
                        connectionstyle="arc3,rad=.35",
                    ),
                )
            for parent in row["parents"]:
                ax.annotate(
                    "",
                    xy=(x, y),
                    xytext=positions[parent],
                    arrowprops=dict(
                        arrowstyle="->", shrinkA=10, shrinkB=10, color="#88a1b4"
                    ),
                )
            ax.scatter([x], [y], s=80, color=_COLORS[0], zorder=3)
            ax.annotate(
                row["label"],
                (x, y),
                xytext=(0, 10),
                textcoords="offset points",
                ha="center",
                fontsize=8,
            )
        ax.margins(0.18, 0.25)
        ax.set_axis_off()


def plot(
    source: Any,
    kind: str | None = None,
    *,
    x: str | None = None,
    y: str | None = None,
    ax: Any = None,
    style: Any = None,
    full: bool = False,
    scope: str | None = None,
) -> Plot:
    """Plot a CALM object or ordered scientific observations without running science.

    Pareto uses recorded membership in one search by default. For kind="pareto",
    set scope="collection" to recompute membership over the supplied occurrences.
    This includes mixed searches and cannot recover discarded matches.
    Rows preserve is_pareto for the original search and in_front for the plot.
    Matching kinds are pareto, tradeoff, strain, mismatch, orientations,
    terminations and systems. Other kinds are partition, registry,
    registry_history, convergence, energy, structure and provenance.
    Omit kind for the object's default. Choose numeric x and y for tradeoff,
    x for energy (strain, area_A2, thickness_A or system), or y for a
    convergence trace. Supply Matplotlib axes or a scoped style.
    The view unpacks into figure and axes and exposes rows, points, units,
    groups, population and missing positions. Use full=True to draw all
    points. Candidate point plots support linked selection and full export.
    Missing histories or incompatible quantities raise ValueError.
    """
    if scope is not None and (
        kind != "pareto" or scope not in ("collection", "search")
    ):
        raise ValueError("Use scope='collection' or 'search' with kind='pareto'.")
    return _render(observations(source, kind, x, y, scope), ax, style, full)


def plot_sweep(candidates, front, labels, partial, count, *, ax, style, searches=None, origins=(), empty=(), excluded=()):
    """Attach requested pair labels and collection membership to matching observations."""
    from dataclasses import replace

    from calm.analysis.pareto import canonical_d_cell_key
    from calm.viz.observations import matching

    data = matching(candidates, "tradeoff", "n_atoms_estimate", "d_cell")
    members = {id(candidate) for candidate in front}
    for row, candidate, pair in zip(data.rows, candidates, labels, strict=True):
        row.update(
            pair=pair,
            group=f"{pair[0]} / {pair[1]}",
            pooled_pareto=id(candidate) in members,
            in_front=id(candidate) in members,
            pareto_d_cell_key=canonical_d_cell_key(row["d_cell"]),
        )
    scope = f"{count} ordered pair" + ("s" if count != 1 else "")
    if searches is not None:
        for row, name in zip(data.rows, searches, strict=True):
            row.update(group=name, search=name)
        scope = f"{count} saved search" + ("es" if count != 1 else "")
    if empty:
        scope += " · empty: " + ", ".join(empty)
    if excluded:
        scope += " · filtered out: " + ", ".join(excluded)
    if partial:
        scope += " · partial (" + ", ".join(dict.fromkeys(partial)) + ")"
    return _render(
        replace(data, origins=origins, kind="orientation_sweep", title=f"Retained matches · {scope}"),
        ax,
        style,
        True,
    )


def _render(data, ax, style, full):
    try:
        import matplotlib.pyplot as plt
    except ImportError as exc:
        raise ImportError(
            "CALM plotting requires Matplotlib. Check the active Python "
            "environment and reinstall CALM from the checkout or wheel."
        ) from exc
    with plt.style.context(style) if style is not None else nullcontext():
        created = ax is None
        if created:
            width, height = 7.2, 4.6
            if data.kind == "orientation_sweep":
                entries = len({row["group"] for row in data.rows})
                columns = _legend_columns(entries)
                width += 2.2 * (columns - 1)
                height = max(height, 1.4 + 0.2 * ceil((entries + 1) / columns))
            _, ax = plt.subplots(figsize=(width, height), layout="constrained")
        try:
            return Plot(data, ax, full)
        except BaseException:
            if created:
                plt.close(ax.figure)
            raise
