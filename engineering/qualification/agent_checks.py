"""Run selected checkout regression tests in the caller's Python environment."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import shlex
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]

# Focused starting points. The qualification matrix owns the broader profiles.
GROUPS = {
    "agents": (
        "tests/repository/test_coding_agents.py",
        "tests/repository/test_repository_root_ownership_contract.py",
        "tests/unit/engineering/test_agent_tools.py",
    ),
    "api": (
        "tests/architecture/test_public_api_consistency.py",
        "tests/architecture/test_project_public_api_contract.py",
        "tests/architecture/test_snapshot_public_api_m08a.py",
    ),
    "surfaces": (
        "tests/unit/bulk/test_material_snapshot.py",
        "tests/unit/slab/test_surface_snapshot.py",
    ),
    "matching": (
        "tests/unit/interface/test_candidate_collection_m02c1.py",
        "tests/unit/interface/test_candidate_retention_m02c2.py",
        "tests/unit/interface/test_m02d_reduced_b05.py",
    ),
    "build": (
        "tests/unit/interface/test_interface_construction_m03a.py",
        "tests/unit/interface/test_interface_identity_m03b.py",
    ),
    "refinement": (
        "tests/unit/interface/test_standalone_strain_partition_m05a1.py",
        "tests/unit/interface/test_standalone_registry_search_m05a2.py",
    ),
    "energy": (
        "tests/unit/interface/test_standalone_relaxation_energy_m05b.py",
        "tests/unit/interface/test_standalone_manual_references_m05c.py",
        "tests/unit/interface/test_standalone_strained_bulk_excess_m05c.py",
        "tests/unit/interface/test_standalone_surface_work_m05c.py",
    ),
    "storage": (
        "tests/unit/project/test_snapshot_storage_m06a.py",
        "tests/unit/project/test_snapshot_codecs_m06b2.py",
        "tests/unit/project/test_snapshot_project_m06c2.py",
    ),
    "campaign": (
        "tests/unit/project/test_campaign_declarations_m07a1.py",
        "tests/unit/project/test_campaign_execution_qualification_m07a2.py",
        "tests/unit/project/test_campaign_dataset_m07b4.py",
    ),
    "dataset": (
        "tests/unit/project/test_snapshot_dataset_m07b1.py",
        "tests/unit/project/test_snapshot_learning_m07b2a.py",
        "tests/unit/project/test_snapshot_dataset_export_m07b3.py",
    ),
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true", help="Show groups and files")
    parser.add_argument("--dry-run", action="store_true", help="Print without running")
    parser.add_argument("groups", nargs="*", help="One or more names from --list")
    args = parser.parse_args(argv)
    unknown = set(args.groups).difference(GROUPS)
    if unknown:
        parser.error(f"Unknown groups {sorted(unknown)}. See --list.")
    if args.list:
        for group in args.groups or GROUPS:
            print(group, *GROUPS[group], sep="\n  ")
        return 0
    if not args.groups:
        parser.error("Choose at least one group. See --list.")
    paths = list(dict.fromkeys(p for group in args.groups for p in GROUPS[group]))
    missing = [p for p in paths if not (ROOT / p).is_file()]
    if missing:
        parser.error(f"Missing tests {missing}")
    command = [sys.executable, "-m", "pytest", "-q", "-ra", "--tb=short", *paths]
    env = os.environ.copy()
    mode = env.setdefault("SPGLIB_OLD_ERROR_HANDLING", "False")
    print(
        f"SPGLIB_OLD_ERROR_HANDLING={shlex.quote(mode)} {shlex.join(command)}",
        flush=True,
    )
    if args.dry_run:
        return 0
    return subprocess.run(command, cwd=ROOT, env=env, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
