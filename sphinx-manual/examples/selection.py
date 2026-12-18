"""Run in a fresh directory with CALM and the example dependencies installed."""

import calm

surface_a = calm.generate_surfaces(
    calm.tutorial_structure("lif"), miller=(1, 0, 0), layers=4
).one(termination_top="LiF", termination_shift=0)
surface_b = calm.generate_surfaces(
    calm.tutorial_structure("li2o"), miller=(1, 0, 0), layers=4
).one(termination_bottom="O", termination_shift=1)

search = calm.search_interfaces(
    surface_a,
    surface_b,
    settings=calm.SearchSettings(
        max_principal_strain=0.10,
        max_supercell_index=16,
        max_atoms=1200,
        max_candidates=750,
        mismatch_weight=0.5,
    ),
)
print(search.summary())
print(f"{search.n_retained} retained of {search.n_admitted} admitted")
if search.best is None:
    print("No candidate is available to build.")

with calm.verbosity("progress"):
    search = calm.search_interfaces(
        surface_a, surface_b, max_supercell_index=12,
        max_principal_strain=0.15, max_atoms=1000, max_candidates=500,
        mismatch_weight=0.5,
    )
print(search.summary())

import logging  # noqa: E402 - follows the manual’s notebook sequence

log = logging.getLogger("calm.diagnostics")
previous = log.level, log.propagate
file = logging.FileHandler("diagnostics.log", encoding="utf-8")
try:
    log.setLevel(logging.DEBUG)
    log.propagate = False
    log.addHandler(file)
    search = calm.search_interfaces(surface_a, surface_b, max_supercell_index=12)
finally:
    log.removeHandler(file)
    file.close()
    log.setLevel(previous[0])
    log.propagate = previous[1]

candidates = search.candidates
front = search.pareto
print(len(candidates), len(front))
rows = candidates.to_rows()

shortlist = front.where(max_principal_strain=(None, 0.08)).top(5, by="score")
shortlist.write_table("candidates-shortlist.csv")

if not shortlist:
    raise RuntimeError("No retained Pareto match meets the shortlist limit.")
candidate = shortlist[0]
interface = candidate.build()
atoms = interface.to_ase()

with calm.open_project("study.calm") as project:
    project.save(search, name="lif-li2o-100")
    restored = project.load("lif-li2o-100")
    assert restored.verify_identity()
