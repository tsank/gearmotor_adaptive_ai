import json
import sqlite3
from pathlib import Path
from typing import Any


class SQLiteDatabase:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or Path(__file__).resolve().parents[2] / "data" / "gearmotor.sqlite3"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        return connection

    def initialize(self) -> None:
        with self.connect() as connection:
            connection.executescript("""
            CREATE TABLE IF NOT EXISTS failures (id TEXT PRIMARY KEY, payload TEXT NOT NULL, created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS proposals (id TEXT PRIMARY KEY, payload TEXT NOT NULL, created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS policy_versions (id TEXT PRIMARY KEY, parent_id TEXT, status TEXT NOT NULL, payload TEXT NOT NULL, created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS audit_events (id TEXT PRIMARY KEY, event_type TEXT NOT NULL, payload TEXT NOT NULL, created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS experiments (id TEXT PRIMARY KEY, payload TEXT NOT NULL, created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS run_metrics (id TEXT PRIMARY KEY, run_id TEXT NOT NULL, payload TEXT NOT NULL, created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS calibration_observations (id TEXT PRIMARY KEY, payload TEXT NOT NULL, created_at TEXT NOT NULL);
            """)

    def audit(self, event_type: str, payload: dict[str, Any], event_id: str, created_at: str) -> None:
        payload = {"event_id": event_id, "created_at": created_at, **payload}
        with self.connect() as connection:
            connection.execute("INSERT OR REPLACE INTO audit_events (id, event_type, payload, created_at) VALUES (?, ?, ?, ?)", (event_id, event_type, json.dumps(payload, default=str), created_at))

    def put(self, table: str, key: str, payload: dict[str, Any], created_at: str) -> None:
        if table not in {"failures", "proposals", "experiments", "run_metrics", "calibration_observations"}:
            raise ValueError(f"Unsupported document table: {table}")
        column = "run_id, " if table == "run_metrics" else ""
        columns = "id, " + column + "payload, created_at"
        placeholders = "?, " + ("?, " if table == "run_metrics" else "") + "?, ?"
        with self.connect() as connection:
            connection.execute(f"INSERT OR REPLACE INTO {table} ({columns}) VALUES ({placeholders})", (key, *(([payload.get("run_id", "")] if table == "run_metrics" else [])), json.dumps(payload, default=str), created_at))

    def list(self, table: str) -> list[dict[str, Any]]:
        with self.connect() as connection:
            return [json.loads(row["payload"]) for row in connection.execute(f"SELECT payload FROM {table} ORDER BY created_at")]


sqlite_database = SQLiteDatabase()
