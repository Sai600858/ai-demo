"""Optional PostgreSQL + MongoDB integration tests.

Two ways to run:
1. Against live Docker Compose services (recommended on Windows):
   $env:REPAIRFLOW_TEST_LIVE_PG="1"
   python -m pytest tests/test_postgres_optional.py -v
   Uses a separate `repairflow_test` PostgreSQL schema and MongoDB database so
   the main `repairflow` demo database is untouched.
2. Embedded pgserver + mongomock (Linux/WSL):
   pip install -r requirements.integration.txt
   REPAIRFLOW_TEST_PG=1 python -m pytest tests/test_postgres_optional.py -v
"""
from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor

import pytest

USE_LIVE = os.getenv("REPAIRFLOW_TEST_LIVE_PG") == "1"
USE_EMBEDDED = os.getenv("REPAIRFLOW_TEST_PG") == "1"

pytestmark = pytest.mark.skipif(
    not (USE_LIVE or USE_EMBEDDED),
    reason="Optional PostgreSQL test (set REPAIRFLOW_TEST_LIVE_PG=1 or REPAIRFLOW_TEST_PG=1)",
)


@pytest.fixture
def store(tmp_path, monkeypatch):
    from repairflow.storage import PostgresStore

    if USE_LIVE:
        import psycopg
        from pymongo import MongoClient

        base_url = os.getenv(
            "DATABASE_URL",
            "postgresql://repairflow:repairflow@127.0.0.1:5432/repairflow",
        )
        mongo_url = os.getenv("MONGO_URL", "mongodb://127.0.0.1:27017")
        test_db_name = "repairflow_test"

        # Reset dedicated test schema/tables cleanly without touching main demo data.
        admin_url = base_url.rsplit("/", 1)[0] + "/postgres"
        with psycopg.connect(admin_url, autocommit=True) as conn:
            conn.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE datname = %s AND pid <> pg_backend_pid()",
                (test_db_name,),
            )
            conn.execute(f"DROP DATABASE IF EXISTS {test_db_name}")
            conn.execute(f"CREATE DATABASE {test_db_name}")

        test_pg_url = base_url.rsplit("/", 1)[0] + f"/{test_db_name}"
        monkeypatch.setenv("DATABASE_URL", test_pg_url)
        monkeypatch.setenv("MONGO_URL", mongo_url)
        monkeypatch.setenv("MONGO_DB", test_db_name)

        mongo_client = MongoClient(mongo_url, serverSelectionTimeoutMS=2500)
        mongo_client.drop_database(test_db_name)

        s = PostgresStore()
        s.init()
        try:
            yield s
        finally:
            s.mongo.close()
            mongo_client.drop_database(test_db_name)
            mongo_client.close()
            with psycopg.connect(admin_url, autocommit=True) as conn:
                conn.execute(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = %s AND pid <> pg_backend_pid()",
                    (test_db_name,),
                )
                conn.execute(f"DROP DATABASE IF EXISTS {test_db_name}")
        return

    import mongomock
    import pgserver
    import pymongo

    server = pgserver.get_server(tmp_path / "pg", cleanup_mode="delete")
    monkeypatch.setenv("DATABASE_URL", server.get_uri())
    monkeypatch.setattr(pymongo, "MongoClient", mongomock.MongoClient)
    s = PostgresStore()
    s.init()
    yield s
    server.cleanup()


def run(store, request_id, replies, visit="V01", fail=False):
    from repairflow.extraction import Extractor
    from repairflow.graph import RepairFlow
    from repairflow.models import CallRequest

    return RepairFlow(store, Extractor("rules")).run(
        CallRequest(
            visit_id=visit,
            request_id=request_id,
            responses=replies,
            inject_failure=fail,
        )
    )


def test_postgres_transactions_and_outbox(store):
    from psycopg.errors import UniqueViolation

    initial = store.snapshot()
    assert len(initial["visits"]) == 10

    with pytest.raises(RuntimeError):
        run(store, "synthetic-failure", ["2"], fail=True)
    assert store.snapshot() == initial

    assert run(store, "cancel", ["2"])["waitlist_filled"] == "WL-W01"
    # Idempotent replay returns identical result without duplicating rows.
    assert run(store, "cancel", ["2"])["waitlist_filled"] == "WL-W01"

    with store.connect() as conn:
        assert conn.execute("SELECT count(*) AS n FROM final_schedule").fetchone()["n"] == 10
        assert conn.execute("SELECT count(*) AS n FROM call_responses").fetchone()["n"] == 1
        assert (
            conn.execute(
                "SELECT count(*) AS n FROM audit_outbox WHERE delivered_at IS NOT NULL"
            ).fetchone()["n"]
            == 1
        )
        assert (
            conn.execute(
                "SELECT count(*) AS n FROM call_runs WHERE request_id='synthetic-failure'"
            ).fetchone()["n"]
            == 0
        )
    assert len(store.audit()) == 1

    # Partial unique index enforces no double booking independently of app code.
    with pytest.raises(UniqueViolation):
        with store.connect() as conn:
            conn.execute("UPDATE visits SET technician_id='T02' WHERE id='WL-W01'")

    urgent = run(store, "urgent", ["1", "There is a burning smell"], visit="V02")
    assert urgent["handoff"]
    assert store.collection.count_documents({"handoff": True}) == 1


def test_postgres_concurrent_reschedules(store):
    from repairflow.storage import validate

    # 16:00-18:00 has two open technician slots; three customers compete concurrently.
    with ThreadPoolExecutor(max_workers=3) as executor:
        futures = [
            executor.submit(
                run,
                store,
                f"concurrent-{i}",
                ["3", "Problem: no power; Landmark: City Mall; 16:00-18:00"],
                f"V0{i}",
            )
            for i in (1, 2, 3)
        ]
        results = [f.result().get("status") for f in futures]

    assert results.count("rescheduled") == 2
    assert results.count("slot_full") == 1
    validate(store.snapshot())
    with store.connect() as conn:
        assert (
            conn.execute(
                "SELECT count(*) AS n FROM final_schedule WHERE slot='16:00-18:00'"
            ).fetchone()["n"]
            == 3
        )


def test_postgres_audit_retry(store, monkeypatch):
    class Down:
        def replace_one(self, *args, **kwargs):
            raise ConnectionError("synthetic Mongo outage")

    collection = store.collection
    monkeypatch.setattr(store, "collection", Down())
    result = run(store, "outage", ["1", "Problem: no power; Landmark: School"])
    assert result["status"] == "confirmed"

    with store.connect() as conn:
        row = conn.execute(
            "SELECT attempts, last_error, delivered_at FROM audit_outbox WHERE request_id='outage'"
        ).fetchone()
        assert row["delivered_at"] is None
        assert row["attempts"] == 1
        assert row["last_error"] == "ConnectionError"

    monkeypatch.setattr(store, "collection", collection)
    assert store.flush() == 1

    with store.connect() as conn:
        row = conn.execute(
            "SELECT attempts, last_error, delivered_at FROM audit_outbox WHERE request_id='outage'"
        ).fetchone()
        assert row["delivered_at"] is not None
        assert row["attempts"] == 2
        assert row["last_error"] is None

    assert store.flush() == 0
    assert collection.count_documents({}) == 1
