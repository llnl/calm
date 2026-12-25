#!/usr/bin/env python3
"""Generate a staged-recipes candidate from the exact CALM release sdist."""
from __future__ import annotations

import argparse
from email import policy
from email.parser import BytesParser
import hashlib
from pathlib import Path
import tarfile
import tomllib

ROOT = Path(__file__).resolve().parents[2]


def prepare(sdist: Path, output: Path, root: Path = ROOT) -> str:
    project = tomllib.loads((root / "pyproject.toml").read_text())["project"]
    name, version = project["name"], project["version"]
    if name != "calm-interface":
        raise ValueError(f"Unexpected distribution name: {name!r}")
    prefix = f"{name.replace('-', '_')}-{version}"
    if sdist.name != f"{prefix}.tar.gz":
        raise ValueError("The source archive must match the release name and version")
    with tarfile.open(sdist, "r:gz") as archive:
        metadata_file = archive.extractfile(f"{prefix}/PKG-INFO")
        if metadata_file is None:
            raise ValueError("Missing package metadata")
        parsed = BytesParser(policy=policy.default).parsebytes(metadata_file.read())
        if parsed["Name"] != name or parsed["Version"] != version:
            raise ValueError("Source archive metadata does not match the release")
    with sdist.open("rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
    source = (
        f"  url: https://files.pythonhosted.org/packages/source/{name[0]}/{name}/{sdist.name}\n"
        f"  sha256: {digest}"
    )
    recipe = (root / "conda-recipe/meta.yaml").read_text()
    if recipe.count("  path: ..") != 1:
        raise ValueError("The local-source recipe has changed")
    recipe = recipe.replace("  path: ..", source)
    recipe = recipe.replace('{% set version = "' + version + '" %}',
                            '{% set version = "' + version + '" %}\n{% set python_min = "3.11" %}')
    recipe = recipe.replace("    - python >=3.11,<3.13\n    - pip",
                            "    - python {{ python_min }}\n    - pip")
    recipe = recipe.replace("    - python >=3.11,<3.13\n    - numpy",
                            "    - python >={{ python_min }},<3.13\n    - numpy")
    recipe = recipe.replace("test:\n  imports:", "test:\n  requires:\n    - python {{ python_min }}\n  imports:")
    # The output is a separate publication recipe; never overwrite the
    # repository's local-source qualification recipe or an existing candidate.
    output.mkdir(parents=True, exist_ok=False)
    (output / "meta.yaml").write_text(recipe, encoding="utf-8")
    (output / "run_test.py").write_bytes((root / "conda-recipe/run_test.py").read_bytes())
    return digest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdist", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    digest = prepare(args.sdist, args.output_dir)
    print(f"Created candidate at {args.output_dir} (SHA256 {digest}).")
    print("Before submission, verify the identical sdist is downloadable from PyPI.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
