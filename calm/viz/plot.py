"""Shared optional Matplotlib plots of already evaluated CALM observations."""

from __future__ import annotations

from contextlib import nullcontext
from typing import Any

import numpy as np

from calm.viz.observations import Observations, observations

_COLORS = ("#176b87", "#c55b26", "#3b8060", "#74539e", "#8a6322", "#a34262")
_CATEGORICAL = {
    "face_a",
    "face_b",
    "miller_a",
    "miller_b",
    "termination",
    "system",
    "case_name",
}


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
    unit = data.units.get(key)
    return f"{name} ({unit})" if unit else name


class Plot:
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
        self._draw(full)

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
        if self.kind == "pareto":
            groups = [
                "Pareto" if r["is_pareto"] else "Other retained" for r in self.rows
            ]
        else:
            groups = [r.get("group", "") for r in self.rows]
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
        for j, (label, indices) in enumerate(positions.items()):
            color = _COLORS[j % len(_COLORS)]
            if self.kind == "pareto":
                color = _COLORS[1] if label == "Pareto" else _COLORS[0]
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
                ax.scatter(
                    x[indices],
                    y[indices],
                    color=color,
                    s=105 if self.kind == "structure" else 30,
                    alpha=0.88,
                    edgecolors="white",
                    linewidth=0.35,
                    label=label,
                    zorder=3 if label == "Pareto" else 2,
                )
        if len(positions) > 1 or self.kind in (
            "pareto",
            "structure",
            "energy",
            "campaign",
        ):
            ax.legend(frameon=False, fontsize="small", loc="best")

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
) -> Plot:
    """Plot a CALM object or ordered scientific observations without running science.

    Matching kinds are pareto, tradeoff, strain, mismatch, orientations,
    terminations and systems. Other kinds are partition, registry,
    registry_history, convergence, energy, campaign, structure and provenance.
    Omit kind for the object's default. Choose numeric x and y for tradeoff,
    x for energy (strain, area_A2, thickness_A or system), or y for a campaign
    metric or convergence trace. Supply Matplotlib axes or a scoped style.
    The view unpacks into figure and axes and exposes rows, points, units,
    groups, population and missing positions. Use full=True to draw all
    points. Missing histories or incompatible quantities raise ValueError.
    """
    try:
        import matplotlib.pyplot as plt
    except ImportError as exc:
        raise ImportError(
            "CALM plotting requires the optional matplotlib package (calm[plot])."
        ) from exc
    data = observations(source, kind, x, y)
    with plt.style.context(style) if style is not None else nullcontext():
        created = ax is None
        if created:
            _, ax = plt.subplots(figsize=(7.2, 4.6), layout="constrained")
        try:
            return Plot(data, ax, full)
        except BaseException:
            if created:
                plt.close(ax.figure)
            raise
