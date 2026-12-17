"""Only durable, complete campaign stages can establish case success."""

from __future__ import annotations

import csv
import inspect
import json
import subprocess
import sys

import pytest

import calm
from calm.project.cli import main

pytest.importorskip("sqlalchemy")


_INTERRUPT = """
import inspect, os, sys, calm
with calm.open_project(sys.argv[1]) as project:
    campaign = project.load("trial")
    calls = 0
    def observe(frame, event, arg):
        global calls
        if event == "call" and frame.f_code is search:
            calls += 1
            if calls == 2:
                if sys.argv[2] == "abrupt":
                    os._exit(73)
                raise KeyboardInterrupt
    search = inspect.unwrap(calm.search_interfaces).__code__
    sys.setprofile(observe)
    try:
        campaign.run()
    except KeyboardInterrupt:
        pass
    finally:
        sys.setprofile(None)
    assert calls == 2
"""


@pytest.mark.parametrize("stop", ["handled", "abrupt"])
def test_case_status_and_exact_resume(tmp_path, capsys, stop):
    directory = tmp_path / "study"
    surface = calm.generate_surfaces(
        calm.tutorial_structure("cu"), miller=(1, 0, 0), layers=2, vacuum=6
    ).one()
    with calm.open_project(directory) as project:
        project.create_campaign(
            name="trial",
            cases=tuple(
                calm.CampaignCase(name, surface, surface, search_settings=calm.SearchSettings(
                    max_supercell_index=1, max_candidates=cap, surface_symmetry_mode="identity_only"
                ))
                for cap, name in enumerate(("a", "b", "c"), start=1)
            ),
            settings=calm.CampaignSettings(("search",)),
        )
    proc = subprocess.run(
        [sys.executable, "-c", _INTERRUPT, str(directory), stop],
        capture_output=True, text=True, timeout=45,
    )
    assert proc.returncode == (73 if stop == "abrupt" else 0), proc.stderr
    with calm.open_project(directory, read_only=True) as project:
        report, = project.load("trial").reports()
    expected = ["completed", "interrupted" if stop == "handled" else "unfinished", "unfinished"]
    assert report.status == ("interrupted" if stop == "handled" else "running")
    assert [case.status for case in report.cases] == expected
    assert [case.stages[0].status for case in report.cases] == expected
    assert [bool(case.stages[0].results) for case in report.cases] == [True, False, False]
    assert [row["status"] for row in report.to_rows()] == expected
    table = tmp_path / "cases.csv"
    report.write_table(table)
    with table.open() as stream:
        assert [row["status"] for row in csv.DictReader(stream)] == expected

    def page(offset=0):
        capsys.readouterr()
        assert main(["inspect", str(directory), "campaigns", "--campaign", "trial",
                     "--offset", str(offset), "--limit", "2"]) == 0
        return json.loads(capsys.readouterr().out)

    first, last = page(), page(2)
    assert first["run_id"] == last["run_id"] == report.run_id
    assert first["has_more"] and not last["has_more"]
    assert [(r["case_name"], r["status"]) for r in first["rows"] + last["rows"]] == list(
        zip(("a", "b", "c"), expected)
    )

    calls = []
    search = inspect.unwrap(calm.search_interfaces).__code__

    def count(frame, event, arg):
        if event == "call" and frame.f_code is search:
            calls.append(frame.f_locals["settings"].max_candidates)

    with calm.open_project(directory) as project:
        campaign = project.load("trial")
        previous = sys.getprofile()
        sys.setprofile(count)
        try:
            resumed = campaign.run(resume=True)
        finally:
            sys.setprofile(previous)
    assert calls == [2, 3]
    with calm.open_project(directory, read_only=True) as project:
        earlier, later = project.load("trial").reports()
    assert [case.status for case in earlier.cases] == expected
    assert later.run_id == resumed.run_id and later.status == "completed"
    for result in (resumed, later):
        assert [case.status for case in result.cases] == ["completed"] * 3
        assert [case.reused for case in result.cases] == [True, False, False]
        assert result.cases[0].source_run_id == report.run_id
    assert page()["run_id"] == later.run_id

def test_explicit_skip_is_distinct_from_a_missing_checkpoint(tmp_path, monkeypatch):
    import calm.interface.search as search

    def fail(*args, **kwargs):
        raise RuntimeError("search failed")

    surface = calm.generate_surfaces(
        calm.tutorial_structure("cu"), miller=(1, 0, 0), layers=2, vacuum=6
    ).one()
    with calm.open_project(tmp_path) as project:
        campaign = project.create_campaign(
            name="skip", cases=(calm.CampaignCase("a", surface, surface),),
            settings=calm.CampaignSettings(("search", "build"), on_error="skip",
                                           build_selection=calm.CampaignBuildSelection("top", n=1)),
        )
        monkeypatch.setattr(search, "search_interfaces", fail)
        immediate = campaign.run()
    with calm.open_project(tmp_path, read_only=True) as project:
        reloaded, = project.load("skip").reports()
    for report in (immediate, reloaded):
        assert report.cases[0].status == "skipped"
        assert [s.status for s in report.cases[0].stages] == ["failed", "not_run"]
