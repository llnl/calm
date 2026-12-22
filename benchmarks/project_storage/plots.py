"""Headless rendering and exact mask qualification on synthetic observations."""

import argparse
import json
from pathlib import Path
import resource
import sys
import tempfile
from time import perf_counter

import numpy as np


def measure(count):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from calm.viz.observations import matching_rows
    from calm.viz.plot import Plot

    positions = np.arange(count)
    x = 4 + positions % 151
    y = (positions % 37) / 500
    start = perf_counter()
    data = matching_rows(
        range(count),
        [
            dict(
                search="synthetic",
                occurrence_id=i,
                rank=i,
                n_atoms_estimate=int(x[i]),
                strain=float(y[i]),
                d_cell=2 * float(y[i]),
            )
            for i in range(count)
        ],
        "tradeoff",
        None,
        None,
    )
    figure, axes = plt.subplots(figsize=(7.2, 4.6), layout="constrained")
    view = Plot(data, axes, False)
    figure.canvas.draw()
    seconds = perf_counter() - start
    displayed = view.displayed
    from matplotlib.backend_bases import MouseEvent

    view.enable_selection()
    start = perf_counter()
    assert len(view.select_rectangle(0, 0, 200, 1)) == count
    select_all = perf_counter() - start
    assert len(view._highlight.get_xdata()) <= 4000
    event = MouseEvent(
        "motion_notify_event", figure.canvas, *axes.transData.transform(view.points[0])
    )
    start = perf_counter()
    for _ in range(20):
        figure.canvas.callbacks.process("motion_notify_event", event)
    hover = perf_counter() - start
    assert view._tooltip.get_visible()
    view.disconnect()
    axes.set_xlim(10, 20)
    axes.set_ylim(0.01, 0.02)
    start = perf_counter()
    picked = view.select_lasso([(4, 0), (104, 0), (4, 0.125)])
    selection = perf_counter() - start
    expected = positions[((x - 4) * 5 + 8 * (positions % 37)) <= 500]
    np.testing.assert_array_equal(picked, expected)
    with tempfile.TemporaryDirectory() as d:
        start = perf_counter()
        (path,) = view.export(Path(d) / "population.png")
        export = perf_counter() - start
        size = path.stat().st_size
    plt.close(figure)
    return dict(
        population=count,
        displayed=displayed,
        selected=len(picked),
        render_s=seconds,
        select_all_s=select_all,
        hover20_s=hover,
        selection_and_redraw_s=selection,
        full_export_s=export,
        png_bytes=size,
        peak_MiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        / (1024**2 if sys.platform == "darwin" else 1024),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("count", type=int, choices=(10000, 100000))
    print(json.dumps(measure(parser.parse_args().count), indent=2))
