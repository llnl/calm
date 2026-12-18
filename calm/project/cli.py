"""Command-line access to the same inspection and export services as Python."""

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
)


def _parser():
    parser = argparse.ArgumentParser(
        prog="calm",
        description=(
            "Inspect a local CALM project. "
            "Commands print JSON. Exit 0 for success, 1 for incomplete or failed checks, 2 for an error."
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
        "path", type=Path, help="new POSCAR, CSV, structure directory or manifest path"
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


def _project_command(args, project):
    if args.command == "summary":
        return project.summary()
    if args.command == "inspect":
        if args.search is not None and args.family != "candidates":
            raise ValueError("Use --search only with candidates.")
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
    raise ValueError(f"Unknown project command: {args.command}")


def _dispatch(args):
    from calm.project.snapshot_project import open_snapshot_project

    if args.command == "validate" and args.manifest is not None:
        from calm.project.manifest import verify_manifest

        potential = None
        if args.project is not None:
            with open_snapshot_project(args.project, read_only=True) as project:
                potential = project.potential
        return verify_manifest(args.manifest, potential=potential)
    if args.project is None:
        raise ValueError("Specify an existing project or --manifest.")
    with open_snapshot_project(args.project, read_only=True) as project:
        return _project_command(args, project)


def main(argv: Sequence[str] | None = None) -> int:
    """Return a script-friendly exit code. Preserve normal argparse help and usage."""
    from calm.operations.reporting import silent

    args = _parser().parse_args(argv)
    try:
        with silent():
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
    return 0


if __name__ == "__main__":
    sys.exit(main())
