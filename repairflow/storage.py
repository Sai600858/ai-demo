"""Repository interfaces: transactional PostgreSQL + MongoDB outbox, or isolated memory."""
from __future__ import annotations

import copy
import hashlib
import json
import os
import threading
from pathlib import Path
from typing import Any, Callable

from .seed import fixture

ROOT = Path(__file__).resolve().parents[1]
TABLES = {
    "customers": "customers",
    "technicians": "technicians",
    "visits": "visits",
    "waitlist": "waiting_list",
}


def fingerprint(request: dict[str, Any]) -> str:
    payload = json.dumps(request, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def validate(data: dict[str, Any]) -> None:
    occupied: set[tuple[str, str, str]] = set()
    customers: set[tuple[str, str]] = set()
    for visit in data["visits"]:
        if visit["status"] == "cancelled":
            continue
        tech_slot = (visit["technician_id"], visit["service_date"], visit["slot"])
        customer_day = (visit["customer_id"], visit["service_date"])
        if tech_slot in occupied or customer_day in customers:
            raise ValueError("Double booking prevented")
        occupied.add(tech_slot)
        customers.add(customer_day)


def schedule(data: dict[str, Any], include_cancelled: bool = False) -> list[dict[str, Any]]:
    techs = {t["id"]: t["name"] for t in data["technicians"]}
    customers = {c["id"]: c["name"] for c in data["customers"]}
    rows = [
        {
            "service_date": v["service_date"],
            "technician_id": v["technician_id"],
            "technician": techs[v["technician_id"]],
            "slot": v["slot"],
            "visit_id": v["id"],
            "customer": customers[v["customer_id"]],
            "appliance": v["appliance"],
            "status": v["status"],
        }
        for v in data["visits"]
        if include_cancelled or v["status"] != "cancelled"
    ]
    return sorted(rows, key=lambda x: (x["service_date"], x["technician_id"], x["slot"], x["visit_id"]))


class MemoryStore:
    def __init__(self, service_date: str | None = None) -> None:
        self.data = fixture(service_date)
        self.results: dict[str, tuple[str, dict[str, Any]]] = {}
        self.documents: dict[str, dict[str, Any]] = {}
        self.responses: list[dict[str, Any]] = []
        self.lock = threading.RLock()

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            return copy.deepcopy(self.data)

    def execute(
        self,
        request: dict[str, Any],
        callback: Callable[[dict[str, Any]], tuple[dict[str, Any], dict[str, Any]]],
    ) -> dict[str, Any]:
        rid = request["request_id"]
        fp = fingerprint(request)
        with self.lock:
            if rid in self.results:
                old_fp, result = self.results[rid]
                if fp != old_fp:
                    raise ValueError("Request ID already used with different input")
                return copy.deepcopy(result)
            working = copy.deepcopy(self.data)
            result, doc = callback(working)
            validate(working)
            self.data = working
            self.documents[rid] = copy.deepcopy(doc)
            self.responses.extend([{"request_id": rid, **r} for r in doc["responses"]])
            self.results[rid] = (fp, copy.deepcopy(result))
            return result

    def audit(self) -> list[dict[str, Any]]:
        with self.lock:
            return copy.deepcopy(list(self.documents.values()))

    def pending_outbox_count(self) -> int:
        return 0

    def flush(self) -> int:
        return 0


class PostgresStore:
    """All schedule changes, call rows, and audit outbox share one PG transaction.

    A global advisory transaction lock keeps concurrency simple for this small
    assignment. Production would partition locks by service date and technician.
    """

    def __init__(self) -> None:
        import psycopg
        from psycopg.rows import dict_row
        from pymongo import MongoClient

        self.psycopg = psycopg
        self.dict_row = dict_row
        self.url = os.getenv(
            "DATABASE_URL", "postgresql://repairflow:repairflow@localhost:5432/repairflow"
        )
        self.mongo = MongoClient(
            os.getenv("MONGO_URL", "mongodb://localhost:27017"),
            serverSelectionTimeoutMS=2500,
        )
        self.collection = self.mongo[os.getenv("MONGO_DB", "repairflow")]["call_audits"]

    def connect(self) -> Any:
        return self.psycopg.connect(self.url, row_factory=self.dict_row, connect_timeout=5)

    def init(self) -> None:
        schema_sql = (ROOT / "sql/schema.sql").read_text(encoding="utf-8")
        with self.connect() as conn:
            conn.execute("SELECT pg_advisory_xact_lock(719381)")
            conn.execute(schema_sql, prepare=False)
            if not conn.execute("SELECT 1 FROM customers LIMIT 1").fetchone():
                self._write(conn, fixture(), {})
        # MongoDB outage should not prevent the scheduler from starting.
        try:
            self.collection.create_index("handoff", name="handoff_lookup")
        except Exception:
            pass

    def _read(self, conn: Any) -> dict[str, list[dict[str, Any]]]:
        data: dict[str, list[dict[str, Any]]] = {}
        for key, table in TABLES.items():
            rows = conn.execute(f"SELECT * FROM {table} ORDER BY id").fetchall()
            for row in rows:
                if "service_date" in row:
                    row["service_date"] = str(row["service_date"])
            data[key] = rows
        return data

    def _write(
        self,
        conn: Any,
        data: dict[str, list[dict[str, Any]]],
        before: dict[str, list[dict[str, Any]]],
    ) -> None:
        # Update existing visits before inserting waitlist replacements so partial
        # unique slot constraints pass immediately without needing deferred checks.
        for key, table in TABLES.items():
            previous = {r["id"]: r for r in before.get(key, [])}
            rows = sorted(data[key], key=lambda x: x["id"] not in previous)
            for row in rows:
                if previous.get(row["id"]) == row:
                    continue
                cols = list(row)
                placeholders = ", ".join(["%s"] * len(cols))
                updates = ", ".join(f"{c}=EXCLUDED.{c}" for c in cols if c != "id")
                conn.execute(
                    f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({placeholders}) "
                    f"ON CONFLICT (id) DO UPDATE SET {updates}",
                    tuple(row[c] for c in cols),
                )

    def snapshot(self) -> dict[str, Any]:
        with self.connect() as conn:
            return self._read(conn)

    def execute(
        self,
        request: dict[str, Any],
        callback: Callable[[dict[str, Any]], tuple[dict[str, Any], dict[str, Any]]],
    ) -> dict[str, Any]:
        from psycopg.types.json import Jsonb

        rid = request["request_id"]
        fp = fingerprint(request)
        with self.connect() as conn:
            conn.execute("SELECT pg_advisory_xact_lock(719381)")
            old = conn.execute(
                "SELECT fingerprint, result FROM call_runs WHERE request_id=%s", (rid,)
            ).fetchone()
            if old:
                if old["fingerprint"] != fp:
                    raise ValueError("Request ID already used with different input")
                result = old["result"]
            else:
                before = self._read(conn)
                working = copy.deepcopy(before)
                result, doc = callback(working)
                validate(working)
                self._write(conn, working, before)
                conn.execute(
                    "INSERT INTO call_runs(request_id, visit_id, fingerprint, terminal_status, result) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    (rid, request["visit_id"], fp, result["status"], Jsonb(result)),
                )
                for row in doc["responses"]:
                    conn.execute(
                        "INSERT INTO call_responses(request_id, sequence, response, response_type) "
                        "VALUES (%s, %s, %s, %s)",
                        (rid, row["sequence"], row["response"], row["response_type"]),
                    )
                conn.execute(
                    "INSERT INTO audit_outbox(request_id, document) VALUES (%s, %s)",
                    (rid, Jsonb(doc)),
                )
        self.flush()
        return result

    def pending_outbox_count(self) -> int:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT count(*) AS n FROM audit_outbox WHERE delivered_at IS NULL"
            ).fetchone()
            return int(row["n"])

    def flush(self) -> int:
        """Idempotent MongoDB upsert, then mark delivered; failures stay queued."""
        count = 0
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT request_id, document FROM audit_outbox "
                "WHERE delivered_at IS NULL ORDER BY request_id LIMIT 100"
            ).fetchall()
            for row in rows:
                try:
                    self.collection.replace_one(
                        {"_id": row["request_id"]}, row["document"], upsert=True
                    )
                except Exception as exc:
                    conn.execute(
                        "UPDATE audit_outbox SET attempts = attempts + 1, last_error = %s "
                        "WHERE request_id = %s",
                        (type(exc).__name__, row["request_id"]),
                    )
                    break
                conn.execute(
                    "UPDATE audit_outbox SET delivered_at = now(), attempts = attempts + 1, "
                    "last_error = NULL WHERE request_id = %s",
                    (row["request_id"],),
                )
                count += 1
        return count

    def audit(self) -> list[dict[str, Any]]:
        return list(self.collection.find({}).sort("_id", 1))


def get_store() -> MemoryStore | PostgresStore:
    mode = os.getenv("REPAIRFLOW_STORAGE", "memory").strip().lower()
    if mode == "memory":
        return MemoryStore()
    if mode == "postgres":
        store = PostgresStore()
        store.init()
        return store
    raise ValueError("REPAIRFLOW_STORAGE must be memory or postgres")
