"""Isolate P02 page digest and named membership costs on disposable SQLite rows.

Synthetic keys and small witnesses exercise the production binding functions.
The fixture omits candidate payloads and scientific work. Its file size and
generation time are not estimates for a real project.
"""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from calm.project.storage import compact
from calm.project.storage.store import open_snapshot_store

from .measure import samples


def token(label: str, index: int) -> str:
    return "synthetic:" + sha256(f"{label}/{index}".encode()).hexdigest()


def prepare(path: Path, width: int) -> dict:
    """Create ten searches, timing page hashes and root publication separately."""
    pages_s = bindings_s = 0.0
    insert = "INSERT INTO snapshots(content_id,kind,codec_version,scientific_id,payload) VALUES (?,?,1,?,?)"
    with open_snapshot_store(path) as store, store._engine.begin() as conn:
        conn.exec_driver_sql(
            "UPDATE schema_info SET schema_id='disposable.p02.bindings'"
        )
        surfaces = (("surface_a", 0, "a"), ("surface_b", 0, "b"))
        conn.exec_driver_sql(insert, [(s, "surface", None, "{}") for s in ("a", "b")])
        for j in range(10):
            root, collection = token("root", j), token("collection", j)
            edges = tuple(
                ("candidate", i, token("content", j * width + i)) for i in range(width)
            )
            shift = j * (width - width // 4)
            ids = [token("candidate", shift + i) for i in range(width)]
            conn.exec_driver_sql(
                insert, [(cid, compact.CANDIDATE, ids[i], "{}") for _, i, cid in edges]
            )
            witness = [{"rank": i, "id": sid} for i, sid in enumerate(ids)]
            body = dict(
                member_count=width,
                search_evidence=dict(population_size=width, witness=witness),
            )
            data = compact.encode_parent(
                conn, collection, compact.COLLECTION, body, edges
            )
            conn.exec_driver_sql(insert, (collection, compact.COLLECTION, None, data))
            search_id = token("search", j)
            search = dict(
                scientific_id=search_id,
                member_count=width,
                n_admitted=width,
                population_witness=witness,
                identity_payload=dict(
                    admitted_population_witness={compact._TUPLE: witness},
                    retained_candidate_ids={compact._TUPLE: ids},
                ),
            )
            roots = (("candidate_collection", 0, collection), *surfaces)
            header = compact.encode_parent(conn, root, compact.SEARCH, search, roots)
            conn.exec_driver_sql(insert, (root, compact.SEARCH, search_id, header))
            for owner, links in ((collection, edges), (root, roots)):
                conn.exec_driver_sql(
                    "INSERT INTO snapshot_edges(owner_id,role,ordinal,dependency_id) VALUES (?,?,?,?)",
                    [(owner, *link) for link in links],
                )
            name = f"search-{j}"
            conn.exec_driver_sql("INSERT INTO names VALUES (?,?)", (name, root))
            # Recompute in isolation so input generation, chunk encoding and
            # the ordinary graph write are outside the digest timer.
            start = perf_counter()
            pages = compact._pages(collection, edges, width)
            pages_s += perf_counter() - start
            if pages != compact._header(compact.COLLECTION, data)[1]:
                raise ValueError("Stored page digest differs from measured result")
            start = perf_counter()
            compact.bind(conn, name, root)
            bindings_s += perf_counter() - start
    return dict(
        occurrences=10 * width,
        page_hashes_ms=pages_s * 1000,
        bindings_ms=bindings_s * 1000,
    )


def read(path: Path, width: int) -> dict:
    """Check the final reference of the last search in a fresh process."""
    from sqlalchemy import create_engine

    engine = create_engine(f"sqlite:///{path.as_uri()}?mode=ro&uri=true")
    try:
        with engine.connect() as conn:
            conn.exec_driver_sql("BEGIN")

            def lookup():
                name = "search-9"
                root = conn.exec_driver_sql(
                    "SELECT content_id FROM names WHERE name=?", (name,)
                ).scalar_one()
                return compact.member(conn, name, root, width - 1)[:2]

            return samples(
                lookup,
                (
                    token("content", 10 * width - 1),
                    token("candidate", 9 * (width - width // 4) + width - 1),
                ),
                21,
            )
    finally:
        engine.dispose()


def main() -> None:
    from .__main__ import environment, fresh

    print(json.dumps(environment()), flush=True)
    for width in (1000, 10000):
        for trial in range(1, 4):
            with TemporaryDirectory(prefix="calm-p02-binding-") as directory:
                path = Path(directory) / "disposable.sqlite"
                result = dict(
                    trial=trial,
                    write=fresh(prepare, path, width),
                    read=fresh(read, path, width),
                )
                print(json.dumps(result, allow_nan=False), flush=True)


if __name__ == "__main__":
    main()
