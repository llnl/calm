"""Public campaign declaration constructor helpers."""

from __future__ import annotations

from typing import Any

def create_campaign_declaration(project: Any, *, name: str, cases: Any, settings: Any):
    """Resolve and persist a version-1 declaration; do not execute any stage."""
    from calm.project.snapshot_project import SnapshotProject

    if not isinstance(project, SnapshotProject):
        raise TypeError("Campaign declarations require the snapshot Project returned by calm.open_project().")
    return project._create_campaign_snapshot_declaration(name=name, cases=cases, settings=settings)
