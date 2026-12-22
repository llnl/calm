from __future__ import annotations

import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
API_CONTRACT = ROOT / "engineering" / "architecture" / "current-public-contract.json"
PUBLIC_PROSE_PATHS = (
    ROOT / "README.md",
    ROOT / "public_api.md",
    ROOT / "examples" / "README.md",
    ROOT / "examples" / "in_memory" / "README.md",
    ROOT / "examples" / "with_project" / "README.md",
    ROOT / "examples" / "recipes" / "README.md",
    ROOT / "examples" / "research" / "README.md",
    *sorted((ROOT / "docs" / "use").glob("*.md")),
    *sorted((ROOT / "docs" / "learn").glob("*.md")),
)
PROJECT_CALL_RE = re.compile(r"\bproject\.([A-Za-z_]\w*)\s*\(")
WORKSPACE_CALL_RE = re.compile(r"\bws\.([A-Za-z_]\w*)\s*\(")
FORBIDDEN_WORKSPACE_PATTERNS = {
    "slab_a_id=": "Use typed Surface inputs, not legacy Workspace IDs.",
    "slab_b_id=": "Use typed Surface inputs, not legacy Workspace IDs.",
}


def _project_methods() -> set[str]:
    import calm

    contract = json.loads(API_CONTRACT.read_text(encoding="utf-8"))
    methods = {row["name"] for row in contract["project_methods"]}
    assert all(callable(getattr(calm.Project, name)) for name in methods)
    return methods


def _public_prose() -> tuple[Path, ...]:
    missing = [path.relative_to(ROOT).as_posix() for path in PUBLIC_PROSE_PATHS if not path.is_file()]
    assert missing == [], f"Missing public prose files: {missing}"
    return PUBLIC_PROSE_PATHS


def test_public_prose_uses_supported_project_methods_not_workspace() -> None:
    methods = _project_methods()
    offenders: list[str] = []

    for path in _public_prose():
        rel = path.relative_to(ROOT).as_posix()
        for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            for match in PROJECT_CALL_RE.finditer(line):
                method = match.group(1)
                if method not in methods:
                    offenders.append(
                        f"{rel}:{line_number}: project.{method}(...) is not a public Project method"
                    )
            if WORKSPACE_CALL_RE.search(line):
                offenders.append(f"{rel}:{line_number}: retired Workspace call")

    assert offenders == [], "Unsupported project calls in public prose:\n" + "\n".join(offenders)


def test_public_prose_avoids_stale_workspace_signature_patterns() -> None:
    offenders: list[str] = []

    for path in _public_prose():
        rel = path.relative_to(ROOT).as_posix()
        for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            for pattern, reason in FORBIDDEN_WORKSPACE_PATTERNS.items():
                if pattern in line:
                    offenders.append(f"{rel}:{line_number}: contains {pattern!r}. {reason}")

    assert offenders == [], "Public prose contains stale Workspace signatures:\n" + "\n".join(offenders)
