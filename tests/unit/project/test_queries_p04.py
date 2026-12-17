"""P04 scientific inventory queries against independent in-memory populations."""

from collections import defaultdict
from contextlib import closing
import sqlite3

import pytest

pytest.importorskip("sqlalchemy")
import calm
from calm.exceptions import ProjectPersistenceError
from calm.project.storage import codecs, compact
from tests.unit.project.test_discovery_p04 import search, surface


@pytest.fixture(scope="module")
def searches():
    a = calm.generate_surfaces(
        calm.tutorial_structure("lif"), miller=(1, 0, 0), layers=4, vacuum=15.0
    ).one(termination_top="LiF", termination_shift=0)
    b = calm.generate_surfaces(
        calm.tutorial_structure("li2o"), miller=(1, 0, 0), layers=4, vacuum=15.0
    ).one(termination_bottom="O", termination_shift=1)
    return {
        name: calm.search_interfaces(
            a,
            b,
            max_principal_strain=0.15,
            max_supercell_index=index,
            max_atoms=1000,
            max_candidates=500,
            mismatch_weight=weight,
        )
        for name, index, weight in (
            ("first", 10, 1.0),
            ("second", 10, 0.0),
            ("third", 12, 0.85),
        )
    }


@pytest.fixture(scope="module")
def study(tmp_path_factory, searches):
    path = tmp_path_factory.mktemp("ranks")
    with calm.open_project(path) as p:
        for name, source in searches.items():
            p.save(source, name=name)
        p.save(searches["first"], name="alias")
    return path


def test_three_original_ranks_and_exact_contributors(study, searches):
    examples = [
        searches[name][rank] for name, rank in zip(searches, (3, 17, 8), strict=True)
    ]
    sid = examples[0].scientific_id
    assert {c.scientific_id for c in examples} == {sid}
    assert [c.rank for c in examples] == [3, 17, 8]
    with calm.open_project(study, read_only=True) as p:
        identities = p.candidates().where("scientific_id", "==", sid)
        (shared,) = identities.page()
        assert (
            identities.count() == 1
            and shared.variants == 3
            and shared.content_id is None
        )
        assert identities.expand(shared).count() == 3
        for key in ("rank", "score", "is_pareto", "pareto_rank"):
            with pytest.raises(ValueError, match="search.*aggregate"):
                identities.where(key, "is_present")
            with pytest.raises(ValueError, match="search.*aggregate"):
                p.candidates(occurrences=True).order_by(key)
        assert (
            p.candidates(search="second")
            .where("scientific_id", "==", sid)
            .where("rank", "<", 5)
            .count()
            == 0
        )
        assert identities.aggregate("rank", "max").where("rank", "<", 5).count() == 0
        best = (
            identities.aggregate("rank", "min")
            .where("rank", "<", 5)
            .order_by("rank")
            .limit(1)
        )
        (entry,) = best.page()
        assert best.count() == 1 and entry.details["min_rank"] == 3
        assert entry.details["contributors"] == 3 and "min rank 3" in entry.label
        with pytest.raises(ValueError, match="expand"):
            p.load(entry)
        with pytest.raises(ValueError, match="originating"):
            identities.expand(entry)
        with pytest.raises(ValueError, match="search"):
            best.expand(entry).where("rank", "<", 5)
        rows = best.expand(entry).page()
        assert {p.load(r).occurrence_id for r in rows} == {
            c.occurrence_id for c in examples
        }
        assert {r.details["rank"] for r in rows} == {3, 8, 17}
        assert [c.rank for c in examples if c.score > 0.52] == [17]
        # Rank 3 and score > 0.52 occur on different rows.
        assert best.where("score", ">", 0.52).count() == 0
        (restricted,) = best.where("score", "<", 0.52).page()
        assert restricted.variants == 2
        assert {
            r.details["rank"]
            for r in best.where("score", "<", 0.52).expand(restricted).page()
        } == {3, 8}


def test_aggregate_same_occurrence_matches_reference_loop(study, searches):
    with calm.open_project(study, read_only=True) as p:
        view = (
            p.candidates()
            .aggregate("rank", "min")
            .where("rank", "<", 15)
            .where("score", ">", 0.52)
            .order_by("rank")
        )
        # Rank always refers to the declared aggregate. Other fields describe contributors.
        by_id = defaultdict(list)
        for result in searches.values():
            for c in result:
                if c.score > 0.52:
                    by_id[c.scientific_id].append(c)
        expected = sorted(
            (min(c.rank for c in group), sid, len(group))
            for sid, group in by_id.items()
            if min(c.rank for c in group) < 15
        )
        assert expected and view.count() == len(expected)
        actual = [
            (r.details["min_rank"], r.scientific_id, r.variants) for r in view.page()
        ]
        assert actual == expected
        with pytest.raises(ValueError, match="Separate occurrence"):
            view.where(("or", ("rank", "<", 3), ("score", "<", 0.6)))


def test_order_limit_groups_and_boolean_units(study, searches, monkeypatch):
    result = searches["third"]

    def strain(c):
        return max(abs(x) for x in c.principal_strains)

    expected = sorted(
        (
            i
            for i, c in enumerate(result)
            if 0.01 <= strain(c) <= 0.15
            and (c.is_pareto or (c.rank >= 5 and c.score < 0.8))
        ),
        key=lambda i: (strain(result[i]), -result[i].score, i),
    )[:17]
    assert len(expected) == 17

    def forbidden(*args, **kwargs):
        pytest.fail("query reconstructed scientific data")

    with calm.open_project(study, read_only=True) as p, monkeypatch.context() as patch:
        patch.setattr(codecs, "decode_stored_record", forbidden)
        patch.setattr(compact, "restore", forbidden)
        criteria = (
            "or",
            ("is_pareto", "==", True),
            ("and", ("rank", ">=", 5), ("not", ("score", ">=", 0.8))),
        )
        view = (
            p.candidates(search="third")
            .where("strain", "between", (1, 15), unit="%")
            .where(criteria)
            .order_by("strain")
            .order_by("score", descending=True)
            .limit(17)
        )
        assert view.count() == 17
        pages = [view.page(limit=5, offset=o) for o in range(0, 20, 5)]
        assert [row.ordinal for page in pages for row in page] == expected
        assert [pg.has_more for pg in pages] == [True, True, True, False]
        assert not view.page(offset=17)
        assert (
            p.candidates().where("strain", "<=", 0.05).count()
            == p.candidates().where("strain", "<=", 5, unit="%").count()
        )
        rows = (
            p.candidates(search="third")
            .group_by("is_pareto")
            .order_by("rank")
            .page(limit=100)
        )
        assert [r.ordinal for r in rows] == sorted(
            range(len(result)), key=lambda i: (result[i].is_pareto, i)
        )
        for r in rows:
            assert r.details["group_size"] == sum(
                c.is_pareto == result[r.ordinal].is_pareto for c in result
            )


def test_typed_conditions_and_named_relationships(study):
    with calm.open_project(study, read_only=True) as p:
        assert p.materials().where("formula", "==", "LiF").count() == 1
        assert (
            p.surfaces()
            .where("miller", "==", (1, 0, 0))
            .where("formula", "==", "LiF")
            .count()
            == 1
        )
        assert p.searches().where("name", "==", "alias").count() == 1
        assert p.searches().where("name", "==", "' OR 1=1 --").count() == 0
        assert p.searches().where("n_retained", ">", 30).page()[0].names == ("third",)
        assert (
            p.candidates()
            .where("formula_a", "==", "LiF")
            .where("termination_b", "==", "O")
            .count()
            > 0
        )
        assert p.candidates().where("formula_b", "==", "LiF").count() == 0
        assert p.candidates().where("upstream_of", "==", "first").count() == 30
        assert (
            p.candidates().where("name", "is_missing").count() == p.candidates().count()
        )
        with pytest.raises(ValueError, match="Unsupported"):
            p.materials().where("strain", "==", 0.1)
        with pytest.raises(ValueError, match="unit"):
            p.candidates().where("strain", "<", 0.1, unit="eV")
        with pytest.raises(ValueError, match="finite"):
            p.candidates().where("strain", "<", float("nan"))
        with pytest.raises(TypeError, match="bool"):
            p.candidates().where("buildable", "==", 1)
        with pytest.raises(ValueError, match="comparison"):
            p.materials().where("formula", "= 'a' OR 1=1 --", "x")
        with pytest.raises(ValueError, match="positive"):
            p.results().limit(0)


def test_provenance_and_operations(tmp_path):
    source = search(surface(), surface("ni"))
    with calm.open_project(tmp_path, potential=calm.Potential("ase", "EMT")) as p:
        p.save(source, name="source")
        built = source[1].build()
        p.save(built, name="target")
        with p._record():
            energy = calm.evaluate_energy(built, potential=p.potential)
            with pytest.raises(ValueError):
                calm.relax_interface(built, potential=p.potential, steps=-1)
        p.save(energy, name="energy")
        assert p.structures().where("downstream_of", "==", "source").count() == 1
        assert p.materials().where("upstream_of", "==", "energy").count() == 2
        assert p.candidates().where("upstream_of", "==", "target").count() == 1
        assert p.searches().where("upstream_of", "==", "target").count() == 1

        def operation(name, status):
            return ("and", ("operation", "==", name), ("status", "==", status))

        assert (
            p.results()
            .where(("producer", operation("evaluate_energy", "completed")))
            .count()
            == 1
        )
        assert (
            p.structures()
            .where(("consumer", operation("evaluate_energy", "failed")))
            .count()
            == 0
        )
        assert (
            p.structures()
            .where(("consumer", operation("relax_interface", "failed")))
            .count()
            == 1
        )
        assert p.results().where("converged", "is_missing").count() == 1
        assert p.results().where("total_energy_eV", "is_present").count() == 1


def test_missing_occurrence_cannot_disappear_behind_a_filter(tmp_path):
    with calm.open_project(tmp_path) as p:
        p.save(search(surface(), surface("ni")), name="a")
    with closing(sqlite3.connect(tmp_path / "calm.sqlite")) as db:
        db.execute("DELETE FROM candidate_occurrences WHERE rank=1")
        db.commit()
    with calm.open_project(tmp_path, read_only=True) as p:
        with pytest.raises(ProjectPersistenceError, match="projection"):
            p.candidates().where("strain", "<", 1).count()
        with pytest.raises(ProjectPersistenceError, match="count"):
            p.candidates(search="a").where("rank", ">", 2).page()


def test_filtered_membership_across_chunks_in_fresh_reader(tmp_path, searches):
    import subprocess
    import sys

    source = searches["first"]
    wide = calm.search_interfaces(
        source.surface_a,
        source.surface_b,
        max_principal_strain=0.15,
        max_supercell_index=20,
        max_atoms=1500,
        max_candidates=1000,
    )
    assert len(wide) == 429 and not wide[428].is_pareto
    with calm.open_project(tmp_path) as p:
        p.save(wide, name="wide")
    path = tmp_path / "calm.sqlite"
    before = path.read_bytes()
    child = subprocess.run(
        [
            sys.executable,
            "-c",
            """
from unittest.mock import patch
import sys
import calm
from calm.project.storage import codecs
with (
    patch('calm.interface.search.find_prototypes',side_effect=AssertionError('search')),
    patch('ase.calculators.calculator.Calculator.__init__',side_effect=AssertionError('calculator')),
    patch.object(codecs,'decode_search_result',side_effect=AssertionError('full decode')),
    patch.object(codecs,'decode_candidate',wraps=codecs.decode_candidate) as decode,
):
    with calm.open_project(sys.argv[1],read_only=True) as p:
        view=p.candidates(search="wide").where(("or",("rank","between",(127,128)),("rank","==",428))).order_by("rank",descending=True)
        assert view.count()==3
        page=view.page(limit=2)
        assert page.has_more and [r.ordinal for r in page]==[428,128]
        assert [r.ordinal for r in view.page(offset=2)]==[127]
        assert decode.call_count==0
        exact=p.load(page[0])
    print(exact.occurrence_id,exact.build().scientific_id)
    assert decode.call_count==1
""",
            str(tmp_path),
        ],
        text=True,
        capture_output=True,
        check=True,
    )
    assert child.stdout.split() == [
        wide[428].occurrence_id,
        wide[428].build().scientific_id,
    ]
    assert path.read_bytes() == before
    with closing(sqlite3.connect(path)) as db:
        db.execute(
            "UPDATE snapshot_edges SET dependency_id=(SELECT dependency_id FROM snapshot_edges WHERE role='candidate' AND ordinal=127) WHERE role='candidate' AND ordinal=128"
        )
        db.commit()
    with calm.open_project(tmp_path, read_only=True) as p:
        with pytest.raises(ProjectPersistenceError, match="membership"):
            p.candidates(search="wide").where("rank", "==", 127).page()


def test_refresh_and_versioned_parameters(tmp_path, searches):
    import json
    from calm.project.storage.discovery import Query

    with calm.open_project(tmp_path) as p:
        p.save(searches["first"], name="one")
        view = (
            p.candidates()
            .aggregate("rank", "min")
            .where("strain", "<=", 15, unit="%")
            .where(("or", ("rank", "==", 3), ("rank", "between", (5, 8))))
            .group_by("buildable")
            .order_by("rank")
            .limit(12)
        )
        before = view.count()
        definition = json.loads(json.dumps(view._query.definition()))
        assert Query.from_definition(definition) == view._query
        with pytest.raises(ValueError, match="version"):
            Query.from_definition(dict(definition, version=2))
        definition["parameters"]["ordering"] = [["rank; DROP TABLE names", False]]
        with pytest.raises(ValueError, match="Unsupported"):
            Query.from_definition(definition)
        p.save(searches["third"], name="three")
        with pytest.raises(ProjectPersistenceError, match="Stale"):
            view.page()
        assert view.refresh().count() != before
