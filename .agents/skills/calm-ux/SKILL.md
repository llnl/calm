---
name: calm-ux
description: Evaluate CALM workflows from a researcher's perspective, including Python discoverability, notebook inspection, CLI tasks, saved studies, HPC recovery and locating outputs.
---

# Walk one user's path

Choose one task and the point at which the scientist knows it succeeded.
Use checkout-relative paths. Check `public_api.md`, `calm/api.py`,
`examples/README.md` and the relevant page in `sphinx-manual/source/` for current behavior.
Use `design/project-redesign.md` for proposed scenarios. A design sketch
alone does not establish that a workflow runs.

1. Trace only public entry points. Record required extras, names, IDs,
   defaults and side effects. Check what autocomplete, type hints, repr,
   summaries and errors reveal about the next operation. Flag any need to
   read an internal schema or open a project for standalone science.
2. Follow an exact non-Pareto candidate or ordered shortlist through the
   affected steps. Check population scope, revisions, saving and reopening.
   Surface silent substitutions and confusing differences between an object
   and a particular search occurrence.
3. Try a realistic recovery path such as an ambiguous termination, empty
   search, missing trajectory or interrupted batch. Can a scientist resume
   the right work and find a requested POSCAR or plot without hunting for
   internal paths? For HPC examine user-controlled scripts and collection
   without submitting jobs.

For advisory review, trace supplied evidence and identify missing observations.
When testing is in scope, the API group in
`engineering/qualification/agent_checks.py` checks the public boundary.
Keep task completion, errors and unnecessary steps distinct from visual styling.
Report the first friction point and an observable improvement. Label predicted
user behavior separately from actual user observations.
