"""Command-line access to the same project, export and batch services as Python."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Sequence


_FAMILIES = (
    "materials",
    "surfaces",
    "searches",
    "candidates",
    "structures",
    "results",
    "campaigns",
    "datasets",
)
_OPERATIONS = ("build", "characterize", "evaluate_energy", "relax_interface")


def _parser():
    parser = argparse.ArgumentParser(
        prog="calm",
        description=(
            "Inspect a local CALM project and run trusted batch plans. "
            "Commands print JSON. Exit 0 for success, 1 for incomplete or failed checks or work, 2 for an error."
        ),
    )
    commands = parser.add_subparsers(dest="command", required=True)

    def project_command(name, help):
        sub = commands.add_parser(name, help=help, description=help)
        sub.add_argument("project", type=Path, help="existing CALM project directory")
        return sub

    project_command("summary", "Count scientific inventories and recorded outcomes.")
    inspect = project_command("inspect", "Read a bounded page of an inventory.")
    inspect.add_argument("family", choices=_FAMILIES)
    inspect.add_argument("--campaign", help="show latest case statuses for one named campaign")
    inspect.add_argument(
        "--search", help="saved search name for the candidates inventory"
    )
    inspect.add_argument(
        "--offset", type=int, default=0, help="zero-based first position"
    )
    inspect.add_argument("--limit", type=int, default=20, help="page size, 1 to 200")
    validate = commands.add_parser(
        "validate", help="Check project provenance or verify a trusted manifest."
    )
    validate.add_argument(
        "project",
        type=Path,
        nargs="?",
        help="project to check or potential scope for a manifest",
    )
    validate.add_argument(
        "--manifest",
        type=Path,
        help="check this manifest against local software and resources",
    )
    export = project_command(
        "export", "Export a saved object, selection or project manifest."
    )
    export.add_argument(
        "path", type=Path, help="new POSCAR, CSV, batch directory or manifest path"
    )
    export.add_argument(
        "--name", help="exact saved name, omit only for a full manifest"
    )
    export.add_argument(
        "--manifest", action="store_true", help="write reproducibility evidence"
    )
    export.add_argument(
        "--metadata",
        choices=("json", "yaml"),
        help="add a companion for portable output",
    )
    prepare = project_command(
        "prepare", "Freeze ordered saved inputs in an independent batch."
    )
    prepare.add_argument(
        "directory", type=Path, help="destination for plan.json and inputs.zip"
    )
    prepare.add_argument(
        "names",
        nargs="+",
        help="saved names, including queries or selections, in work order",
    )
    prepare.add_argument("--operation", choices=_OPERATIONS, required=True)
    prepare.add_argument(
        "--jobs", type=int, default=1, help="number of contiguous job partitions"
    )
    prepare.add_argument("--settings", help="JSON object of operation settings")
    prepare.add_argument(
        "--retention", choices=("final", "history", "trajectory"), default="final"
    )

    def batch_arguments(sub):
        sub.add_argument(
            "plan", type=Path, help="trusted plan file or original plan directory"
        )
        sub.add_argument(
            "--output-directory",
            type=Path,
            help="worker results location, defaults to plan directory",
        )

    run = commands.add_parser(
        "run", help="Execute one job without the project database."
    )
    batch_arguments(run)
    run.add_argument("job", type=int, help="zero-based job number")
    run.add_argument(
        "--checkpoint", choices=("periodic", "end", "result"), default="periodic"
    )
    run.add_argument("--every", type=int, default=20, help="periodic item interval")
    run.add_argument("--seconds", type=float, default=30, help="periodic time interval")
    run.add_argument(
        "--scratch", type=Path, help="local scratch for pending checkpoints"
    )
    for sub in (
        commands.add_parser("status", help="Verify worker files and report outcomes."),
        project_command(
            "collect", "Import verified attempts and report incomplete work."
        ),
    ):
        batch_arguments(sub)
        sub.add_argument(
            "--job",
            dest="jobs",
            type=int,
            action="append",
            help="restrict to one zero-based job, repeatable",
        )
    restart = commands.add_parser(
        "restart",
        help="Prepare a retry plan for missing and interrupted items by default.",
    )
    batch_arguments(restart)
    restart.add_argument(
        "--status",
        dest="statuses",
        action="append",
        choices=(
            "missing",
            "interrupted",
            "failed",
            "blocked",
            "unconverged",
            "completed",
        ),
        help="replace the default categories, repeatable",
    )
    restart.add_argument(
        "--index",
        dest="indices",
        type=int,
        action="append",
        help="restrict to original zero-based positions, repeatable",
    )
    restart.add_argument("--reason", help="record why retrying is appropriate")
    return parser


def _entries(value):
    offset = 0
    while True:
        page = value.page(offset=offset, limit=200)
        yield from page
        if not page.has_more:
            break
        offset += len(page)


class _InventoryExport(Sequence):
    """Expose a lazy structure sequence or metadata rows to the shared exporter."""

    def __init__(self, project, source):
        self.project = project
        self.source = source

    def __len__(self):
        return self.source.count()

    def __iter__(self):
        for entry in _entries(self.source):
            yield self.project.load(entry)

    def __getitem__(self, index):
        if isinstance(index, slice):
            return tuple(self[i] for i in range(*index.indices(len(self))))
        if index < 0:
            index += len(self)
        if index < 0:
            raise IndexError(index)
        return self.project.load(self.source.page(offset=index, limit=1)[0])

    def to_rows(self):
        return (entry.to_dict() for entry in _entries(self.source))


def _inputs(project, names):
    from calm.project.discovery import Inventory
    from calm.project.selection import Selection
    from calm.interface.results import InterfaceSearchResult

    for name in names:
        value = project.load(name)
        if isinstance(value, (Inventory, Selection)):
            for entry in _entries(value):
                yield project.load(entry)
        elif isinstance(value, InterfaceSearchResult):
            yield from value
        else:
            yield value


def _describe(path):
    if path is None:
        return dict(plan=None, jobs=0, indices=[])
    from calm.project.batch.plan import read_plan

    _, work, key = read_plan(path)
    return dict(
        plan=str(path),
        plan_id=key,
        jobs=len(work["jobs"]),
        indices=[i for job in work["jobs"] for i in job],
    )


def _project_command(args, project):
    if args.command == "summary":
        return project.summary()
    if args.command == "inspect":
        if args.search is not None and args.family != "candidates":
            raise ValueError("Use --search only with candidates.")
        if args.campaign is not None:
            from calm.project.discovery import campaign_case_page

            if args.family != "campaigns":
                raise ValueError("Use --campaign only with campaigns.")
            return campaign_case_page(project, args.campaign, args.offset, args.limit)
        inventory = (
            project.candidates(search=args.search)
            if args.family == "candidates"
            else getattr(project, args.family)()
        )
        page = inventory.page(offset=args.offset, limit=args.limit)
        return dict(offset=page.offset, has_more=page.has_more, rows=page.to_rows())
    if args.command == "validate":
        audit = project.preview_cleanup()
        return dict(
            status="verified",
            database_bytes=audit.database_bytes,
            free_bytes=audit.free_bytes,
        )
    if args.command == "collect":
        return project.collect_batch(
            args.plan, output_directory=args.output_directory, jobs=args.jobs
        )
    if args.command == "export":
        from calm.operations.export import export
        from calm.project.discovery import Inventory
        from calm.project.selection import Selection

        if args.manifest:
            if args.metadata is not None:
                raise ValueError("A manifest already contains metadata.")
            paths = (project.export_manifest(args.path, result=args.name),)
        else:
            if not args.name:
                raise ValueError("Give a saved --name or request --manifest.")
            value = project.load(args.name)
            if isinstance(value, (Inventory, Selection)):
                value = _InventoryExport(project, value)
            paths = export(value, args.path, metadata=args.metadata)
        return dict(paths=list(map(str, paths)))
    from calm.project.batch.plan import controls, _write_plan, TYPES
    from calm.project.storage.store import _strict_object

    settings = None
    if args.settings is not None:
        cls = TYPES[args.operation][0]
        fields = json.loads(args.settings, object_pairs_hook=_strict_object)
        if cls is None or not isinstance(fields, dict):
            raise ValueError(
                "Choose JSON object settings for build, evaluate_energy or relax_interface."
            )
        settings = cls(**fields)
    calculator = args.operation in ("evaluate_energy", "relax_interface")
    config = controls(
        args.operation,
        settings,
        project.potential if calculator else None,
        args.retention,
    )
    plan = _write_plan(
        args.directory,
        _inputs(project, args.names),
        config,
        args.jobs,
        None,
        expected_scope=project._store.scope if calculator else None,
    )
    return _describe(plan)


def _dispatch(args):
    from calm.project.snapshot_project import open_snapshot_project

    if args.command == "validate" and args.manifest is not None:
        from calm.project.manifest import verify_manifest

        potential = None
        if args.project is not None:
            with open_snapshot_project(args.project, read_only=True) as project:
                potential = project.potential
        return verify_manifest(args.manifest, potential=potential)
    if hasattr(args, "project"):
        if args.project is None:
            raise ValueError("Specify an existing project or --manifest.")
        write = args.command == "collect"
        if write and not (args.project.expanduser() / "calm.sqlite").is_file():
            raise FileNotFoundError(
                f"Existing project required for collection: {args.project}"
            )
        with open_snapshot_project(args.project, read_only=not write) as project:
            return _project_command(args, project)

    from calm.project.batch.collection import batch_status

    if args.command == "restart":
        from calm.project.batch.restart import restart_batch

        path = restart_batch(
            args.plan,
            statuses=args.statuses or ("missing", "interrupted"),
            indices=args.indices,
            reason=args.reason,
            output_directory=args.output_directory,
        )
        return _describe(path)
    if args.command == "run":
        from calm.project.batch.worker import run_job

        report = run_job(
            args.plan,
            args.job,
            output_directory=args.output_directory,
            checkpoint=args.checkpoint,
            every=args.every,
            seconds=args.seconds,
            scratch=args.scratch,
        )
        report["path"] = str(report["path"])
        if _incomplete(report):
            detail = batch_status(
                args.plan, output_directory=args.output_directory, jobs=[args.job]
            )
            report.update(items=detail["items"], issues=detail["issues"])
        return report
    return batch_status(
        args.plan, jobs=args.jobs, output_directory=args.output_directory
    )


def _incomplete(report):
    return bool(report.get("issues") or set(report["counts"]) - {"completed"})


def main(argv: Sequence[str] | None = None) -> int:
    """Return a script-friendly exit code. Preserve normal argparse help and usage."""
    args = _parser().parse_args(argv)
    try:
        report = _dispatch(args)
        print(json.dumps(report, allow_nan=False))
    except Exception as exc:
        print(
            json.dumps(dict(error=type(exc).__name__, message=str(exc))),
            file=sys.stderr,
        )
        return 2
    if args.command == "validate":
        return int(report["status"] not in ("verified", "match"))
    if args.command in ("run", "status", "collect"):
        return int(_incomplete(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
