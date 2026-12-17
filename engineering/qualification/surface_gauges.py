"""Small deterministic bounded surface gauge workloads with an integer oracle."""

from __future__ import annotations

import argparse
from itertools import product
import sys
from time import perf_counter

import numpy as np

from calm.exceptions import BoundedGaugeSearchError
from calm.slab.oriented._primitive import minimize_shear


def skew_cells():
    """144 ASE row cells in hundredths of an Å, with known continuous centers."""
    for b, x, y in product((80, 140, 290, 430, 720, 890, 1030, 1140, 1250), range(1, 5), range(1, 5)):
        # c_xy = -(x*a + y*b)/10. Both center components round to zero.
        yield ((100, 0, 0), (b, 10, 0), (-10*x - y*b//10, -y, 200))


def minimum(rows, radius, center=(0, 0), *, dimensions=3):
    """Enumerate with Python integers and return the best pair, norm² and boundary status."""
    a, b, c = rows
    x, y = center
    candidates = product(range(x-radius, x+radius+1), range(y-radius, y+radius+1))

    def key(pair):
        p, q = pair
        score = sum((c[i] + p*a[i] + q*b[i])**2 for i in range(dimensions))
        return score, abs(p)+abs(q), abs(p), abs(q), p, q

    p, q = min(candidates, key=key)
    return (p, q), key((p, q))[0], max(abs(p-x), abs(q-y)) == radius


def shear(cell, radius):
    u, v, w = np.eye(3, dtype=int)
    result = minimize_shear(w, u, v, cell.T, search_radius=radius)
    if result[2] != 1:
        raise ValueError("Stacking vector changed the normal repeat.")
    return tuple(result[:2])


def main():
    import resource

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--radius", type=int, required=True)
    radius = parser.parse_args().radius
    rows = tuple(skew_cells())
    cells = [np.array(row) / 100 for row in rows]
    results = []
    start = perf_counter()
    for cell in cells:
        try:
            results.append(shear(cell, radius))
        except BoundedGaugeSearchError as exc:
            if "boundary" not in str(exc):
                raise
            results.append(None)
    elapsed = perf_counter() - start
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    mib = peak / (2**20 if sys.platform == "darwin" else 2**10)
    for row, actual in zip(rows, results, strict=True):
        pair, _, boundary = minimum(row, radius)
        if actual != (None if boundary else pair):
            raise ValueError(f"Unexpected result for {row}: {actual}, optimum {pair}, boundary {boundary}")
    print(f"radius={radius} cases={len(rows)} boundary={results.count(None)} "
          f"elapsed_ms={1000*elapsed:.2f} peak_MiB={mib:.2f}")


if __name__ == "__main__":
    main()
