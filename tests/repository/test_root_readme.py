"""Keep CALM's identity and contribution terms in the repository entry point."""

from pathlib import Path


def test_root_readme_preserves_project_identity_and_terms():
    readme = (Path(__file__).resolve().parents[2] / "README.md").read_text(encoding="utf-8")
    lines = readme.splitlines()
    assert lines[0] == "# CALM: Canonicalized Affine-invariant Lattice Matching for Interface Modeling"
    for heading in ("## Development and support", "## Contributing", "## License"):
        assert lines.count(heading) == 1
    assert """## License

CALM is distributed under the terms of the [MIT License](LICENSE). See [MIT License](LICENSE) and [NOTICE](NOTICE) for details.

All new contributions must be made under the MIT license.

SPDX-License-Identifier: MIT

LLNL-CODE-2024998
""" in readme
