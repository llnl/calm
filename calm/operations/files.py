"""Publish files beside each other without replacing existing paths."""

from __future__ import annotations

from contextlib import contextmanager
from hashlib import sha256
import os
from pathlib import Path
from tempfile import TemporaryDirectory


def checksum(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def external_directory(directory: Path) -> None:
    """Keep user files out of directories reserved for CALM project storage."""
    root = directory.resolve()
    if any((parent / "calm.sqlite").is_file() for parent in (root, *root.parents)):
        raise ValueError("Choose a destination outside the CALM project directory.")


@contextmanager
def staged_files(directory: Path):
    """Link individual files without replacement, rolling back on handled errors."""
    external_directory(directory)
    directory.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory, prefix=".calm-") as temporary:
        staged = {}
        published = []

        def stage(name: str, *, companion: bool = False) -> Path:
            if not name or name in (".", "..") or Path(name).name != name:
                raise ValueError("Expected one output filename.")
            final = directory / name
            if final in staged or os.path.lexists(final):
                raise FileExistsError(final)
            source = Path(temporary) / name
            staged[final] = (source, companion)
            return source

        def publish():
            # A shared companion can describe files staged after it. Publish
            # it only after every data file exists, preserving member order.
            for companions in (False, True):
                for final, (source, companion) in staged.items():
                    if companion == companions:
                        # Register before the syscall. An interrupt can arrive
                        # immediately after the link succeeds. Rollback checks
                        # the inode before removing anything.
                        published.append((final, source))
                        os.link(source, final)
            return tuple(final for final, _ in published)

        try:
            yield stage, publish, published.clear
        except BaseException:
            for final, source in reversed(published):
                try:
                    if os.path.samestat(final.lstat(), source.stat()):
                        final.unlink()
                except FileNotFoundError:
                    pass
            raise


@contextmanager
def staged_table(destination: Path, *, overwrite: bool):
    """Publish one complete CSV, replacing an existing file only by explicit request."""
    if type(overwrite) is not bool:
        raise TypeError("overwrite must be a Boolean.")
    directory = destination.parent
    if overwrite:
        external_directory(directory)
        external_directory(destination.resolve().parent)
        directory.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=directory, prefix=".calm-") as temporary:
            source = Path(temporary) / destination.name
            yield source
            os.replace(source, destination)
    else:
        with staged_files(directory) as (stage, publish, confirm):
            yield stage(destination.name)
            publish()
            confirm()
