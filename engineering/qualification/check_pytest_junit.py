#!/usr/bin/env python3
"""Require a complete passing pytest report with exactly the listed skips."""

from __future__ import annotations

import argparse
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def _read_report(path: Path, minimum: int) -> dict[str, str]:
    root = ET.parse(path).getroot()
    if root.tag == "testsuite":
        suites = [root]
    elif root.tag == "testsuites" and len(root) and all(s.tag == "testsuite" for s in root):
        suites = list(root)
    else:
        raise ValueError("Expected a pytest testsuite or nonempty testsuites report.")

    seen: set[str] = set()
    skipped: dict[str, str] = {}
    for suite in suites:
        cases = suite.findall("testcase")
        if not cases or int(suite.get("tests", "-1")) != len(cases):
            raise ValueError("Empty suite or inconsistent test count.")
        if int(suite.get("errors", "-1")) or int(suite.get("failures", "-1")):
            raise ValueError("Expected explicit zero failures and errors.")
        if any(item.tag not in {"testcase", "properties", "system-out", "system-err"} for item in suite):
            raise ValueError("Unexpected pytest suite entry.")
        count = 0
        for case in cases:
            owner = case.get("file") or case.get("classname")
            name = case.get("name")
            if not owner or not name:
                raise ValueError("Missing test identity.")
            node = f"{owner}::{name}"
            if node in seen:
                raise ValueError(f"Duplicate test result for {node}.")
            seen.add(node)
            if any(item.tag not in {"skipped", "properties", "system-out", "system-err"} for item in case):
                raise ValueError(f"Failed, errored or unsupported result for {node}.")
            outcomes = case.findall("skipped")
            if len(outcomes) > 1:
                raise ValueError(f"Multiple skip results for {node}.")
            if outcomes:
                count += 1
                skipped[node] = outcomes[0].get("message", "")
        if int(suite.get("skipped", "-1")) != count:
            raise ValueError("Inconsistent skip count.")
    if root.tag == "testsuites":
        for field, actual in (("tests", len(seen)), ("skipped", len(skipped)),
                              ("errors", 0), ("failures", 0)):
            if field in root.attrib and int(root.attrib[field]) != actual:
                raise ValueError(f"Inconsistent aggregate {field} count.")
    if len(seen) < minimum:
        raise ValueError(f"Expected at least {minimum} tests, found {len(seen)}.")
    return skipped


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("junit_xml", type=Path)
    parser.add_argument("--allow-skipped", action="append", default=[])
    parser.add_argument("--minimum-tests", type=int, default=1)
    args = parser.parse_args(argv)
    if args.minimum_tests < 1:
        parser.error("--minimum-tests must be positive")
    try:
        skipped = _read_report(args.junit_xml, args.minimum_tests)
    except (OSError, ET.ParseError, ValueError) as exc:
        print(f"Invalid pytest evidence in {args.junit_xml}: {exc}", file=sys.stderr)
        return 1
    allowed = set(args.allow_skipped)
    unexpected = sorted(set(skipped) - allowed)
    missing = sorted(allowed - set(skipped))
    for node_id in sorted(skipped):
        print(f"SKIPPED {node_id}: {skipped[node_id]}")
    if unexpected:
        print("Unexpected skipped tests:", *unexpected, sep="\n  ", file=sys.stderr)
    if missing:
        print("Expected skips missing:", *missing, sep="\n  ", file=sys.stderr)
    return 1 if unexpected or missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
