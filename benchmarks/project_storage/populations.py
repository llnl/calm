"""Seeded storage stress inputs. Synthetic records must never be used for science."""

from __future__ import annotations

from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

import calm

from . import evidence
from .layouts import connect_readonly, copy_schema, encode, flat_reference, one
from .workload import expected, orientation_searches, searches

TUPLE = "__calm_identity_tuple_v1__"


def seed_project(root: Path, mixed: bool = False) -> Path:
    """Validate real search templates once, outside writer timings."""
    path = root / "template.calm"
    path.mkdir()
    inputs = dict(orientation_searches()) if mixed else dict([next(searches())])
    with calm.open_project(path) as project:
        for name, search in inputs.items():
            if not search.n_retained:
                raise ValueError(f"No members in template {name}")
            project.save(search, name=name)
    with calm.open_project(path) as project:
        for name, search in inputs.items():
            if expected(project.load(name)) != expected(search):
                raise ValueError(f"Template {name} changed on reopening")
        return flat_reference(project, root)


def token(role: str, index: int, seed: int) -> str:
    digest = sha256(f"{seed}/{role}/{index}".encode()).hexdigest()
    return f"synthetic:{role}:{digest}"


def template(db: sqlite3.Connection, name: str):
    (root,) = one(db, "SELECT content_id FROM names WHERE name=?", name)
    dependencies = list(
        db.execute(
            "SELECT role,ordinal,dependency_id FROM snapshot_edges WHERE owner_id=? ORDER BY role",
            (root,),
        )
    )
    collection = dependencies[0][2]
    surfaces = dependencies[1:]

    def payload(cid):
        return json.loads(
            one(db, "SELECT payload FROM snapshots WHERE content_id=?", cid)[0]
        )

    candidates = [
        payload(cid)
        for (cid,) in db.execute(
            "SELECT dependency_id FROM snapshot_edges WHERE owner_id=? ORDER BY ordinal",
            (collection,),
        )
    ]
    return payload(root), payload(collection), candidates, surfaces


def populate(
    db: sqlite3.Connection,
    source: sqlite3.Connection,
    *,
    count: int,
    width: int,
    overlap: int,
    seed: int,
) -> dict:
    """Write one reference graph in search order, keeping one search's witnesses.

    Successive searches of a given surface pair share overlap recipes. Shifting changes
    the rank and origin on reuse. Candidate arrays retain real shapes. Keys,
    scalar strains and scores vary deterministically with recipe and occurrence.
    """
    if width < 1 or count < 1 or count % width or not 0 <= overlap <= width:
        raise ValueError("Use whole searches and an overlap between zero and width")
    searches_count = count // width
    names = [
        name
        for (name,) in source.execute(
            "SELECT name FROM names WHERE name LIKE 'orientation-%' ORDER BY name LIMIT ?",
            (searches_count,),
        )
    ] or ["tutorial-12"]
    templates = [template(source, name) for name in names]
    groups = len(templates)
    digest = sha256()
    node_sql = "INSERT INTO snapshots VALUES (?,?,?,?,?)"
    edge_sql = "INSERT INTO snapshot_edges VALUES (?,?,?,?)"

    def node(cid, kind, sid, body):
        data = encode(body)
        digest.update(data.encode())
        db.execute(node_sql, (cid, kind, 1, sid, data))

    # Transfer just the dependency closure for the selected pair, even when
    # the seed database has additional tutorial searches.
    surface_ids = sorted(
        {edge[2] for _, _, _, surfaces in templates for edge in surfaces}
    )
    material_ids = set()
    for surface in surface_ids:
        (material,) = one(
            source, "SELECT dependency_id FROM snapshot_edges WHERE owner_id=?", surface
        )
        material_ids.add(material)
        for cid in (material, surface):
            db.execute(
                "INSERT OR IGNORE INTO snapshots VALUES (?,?,?,?,?)",
                one(source, "SELECT * FROM snapshots WHERE content_id=?", cid),
            )
        db.executemany(
            edge_sql,
            source.execute("SELECT * FROM snapshot_edges WHERE owner_id=?", (surface,)),
        )

    orientations = []
    for group_name, (header, _, pool, _) in zip(names, templates, strict=True):
        recipe = pool[0]["recipe"]
        orientations.append(
            dict(
                name=group_name,
                template_size=len(pool),
                millers=[recipe["miller_a"], recipe["miller_b"]],
                contacts=recipe["identity_recipe"]["contact_roles"],
            )
        )
    for i in range(searches_count):
        repeat, pair = divmod(i, groups)
        base, original, candidates, surfaces = templates[pair]
        # Never let a generated witness replace the template for a later search.
        identity = base["identity_payload"].copy()
        search = dict(base, identity_payload=identity)
        collection = dict(original, search_evidence=original["search_evidence"].copy())
        witnesses = base["population_witness"]
        typed = identity["admitted_population_witness"][TUPLE]
        search_id = token("search", i, seed)
        request_id = token("request", i, seed)
        population = token("population", i, seed).split(":")[-1]
        group = token("collection", i, seed)
        root = token("root", i, seed)
        members, ordinary, detailed, ids = [], [], [], []
        for rank in range(width):
            # Disjoint recipe ID ranges for different ordered surface pairs.
            key = pair * count + repeat * (width - overlap) + rank
            sid = token("candidate", key, seed)
            pos = i * width + rank
            cid = token("node", pos, seed)
            sample = (key + seed) % len(candidates)
            candidate = candidates[sample]
            recipe = candidate["recipe"]
            recipe["prototype_group_key"] = token("pair", key, seed)
            recipe["principal_strains"]["values"] = [
                int(sid[-16:-8], 16) / 2**32 * 0.3 - 0.15,
                int(sid[-8:], 16) / 2**32 * 0.3 - 0.15,
            ]
            recipe["pareto_population_size"] = width
            score = (rank + int(cid[-8:], 16) / 2**32) / width
            candidate.update(
                scientific_id=sid,
                occurrence_id=token("occurrence", pos, seed),
                rank=rank,
                search_request_id=request_id,
            )
            candidate["origin"].update(
                search_id=search_id,
                ordinal=rank,
                rank=rank,
                score=score,
                population_size=width,
                retained_count=width,
                population_digest=population,
            )
            candidate["occurrence"].update(
                candidate_id=sid,
                search_id=search_id,
                search_request_id=request_id,
                ordinal=rank,
                origin_rank=rank,
            )
            node(cid, "interface_candidate", sid, candidate)
            db.executemany(edge_sql, ((cid, *edge) for edge in surfaces))
            members.append((group, "candidate", rank, cid))
            ordinary.append(dict(witnesses[sample], rank=rank, score=score))
            detailed.append(dict(typed[sample], rank=rank, score=score))
            ids.append(sid)
        collection.update(member_count=width)
        collection["search_evidence"].update(
            search_id=search_id,
            population_size=width,
            population_digest=population,
            witness=ordinary,
        )
        node(group, "candidate_collection", None, collection)
        db.executemany(edge_sql, members)
        search.update(
            scientific_id=search_id,
            search_request_id=request_id,
            member_count=width,
            n_admitted=width,
            population_witness=ordinary,
            admitted_population_digest=population,
        )
        identity.update(
            admitted=width,
            retained=width,
            search_request_id=request_id,
            admitted_population_digest=population,
            retained_candidate_ids={TUPLE: ids},
            admitted_population_witness={TUPLE: detailed},
        )
        node(root, "interface_search_result", search_id, search)
        db.executemany(
            edge_sql,
            ((root, *edge) for edge in [("candidate_collection", 0, group), *surfaces]),
        )
        db.execute("INSERT INTO names VALUES (?,?)", (f"synthetic-{i:06}", root))

    return dict(
        searches=searches_count,
        width=width,
        memberships=count,
        unique_recipes=count - (searches_count - groups) * overlap,
        orientations=orientations,
        materials=len(material_ids),
        surfaces=len(surface_ids),
        overlap=overlap,
        seed=seed,
        synthetic_payload_sha256=digest.hexdigest(),
    )


def generate(
    root: Path, source: Path, count: int, width: int, overlap: int, seed: int
) -> dict:
    directory = root / "control.calm"
    directory.mkdir()
    path = directory / "calm.sqlite"
    with (
        closing(connect_readonly(source)) as control,
        closing(sqlite3.connect(path)) as db,
    ):
        copy_schema(db, control, "disposable.p01.synthetic")
        with db:
            result = populate(
                db, control, count=count, width=width, overlap=overlap, seed=seed
            )
    return dict(**result, input_bytes=path.stat().st_size)


def verify(root: Path, layout: str, fixture: dict) -> dict:
    """Compare all restored payloads, IDs, edges and names in bounded space."""
    from .layouts import Reader

    path = root / f"{layout}.sqlite"
    source = root / "control.calm" / "calm.sqlite"
    with (
        closing(connect_readonly(source)) as control,
        closing(connect_readonly(path)) as db,
    ):
        if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise ValueError("Foreign key violation")
        if one(db, "PRAGMA integrity_check") != ("ok",):
            raise ValueError("Failed SQLite integrity check")
        reader = Reader(db, layout)
        sql = "SELECT * FROM snapshots ORDER BY rowid"
        candidates = 0
        for original, row in zip(
            evidence.source_rows(control), db.execute(sql), strict=True
        ):
            cid, kind, _, _, raw = row
            if row[:-1] != original[1:-1]:
                raise ValueError(f"Changed snapshot identity {cid}")
            if kind in evidence.FIELDS:
                header = json.loads(reader.unpack(raw))
                evidence.compare_source(control, original[0], reader, cid, kind, header)
                continue
            if layout != "snapshot":
                body = json.loads(reader.unpack(raw))
                reader.restore(cid, kind, body)
                raw = encode(body)
                del body
            if raw != original[-1]:
                raise ValueError(f"Changed payload {cid}")
            candidates += kind == "interface_candidate"
        counts = {}
        for table in ("snapshot_edges", "names"):
            sql = f"SELECT * FROM {table} ORDER BY rowid"
            counts[table] = 0
            for original, row in zip(
                control.execute(sql), db.execute(sql), strict=True
            ):
                if row != original:
                    raise ValueError(f"Changed {table} row")
                counts[table] += 1
        if (
            candidates != fixture["memberships"]
            or counts["names"] != fixture["searches"]
        ):
            raise ValueError("Unexpected candidate or search count")
        if (
            counts["snapshot_edges"]
            != 3 * candidates + 3 * counts["names"] + fixture["surfaces"]
        ):
            raise ValueError("Unexpected number of dependency edges")
        if layout != "snapshot":
            if one(db, "SELECT count(*) FROM occurrences")[0] != candidates:
                raise ValueError("Unexpected occurrence count")
            if (
                one(db, "SELECT count(*) FROM parts WHERE kind='recipe'")[0]
                != fixture["unique_recipes"]
            ):
                raise ValueError("Unexpected recipe sharing")
    return dict(**counts, candidates=candidates, equal_payloads=True)
