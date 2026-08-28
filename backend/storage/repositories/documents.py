from datetime import datetime, timezone
from typing import Any

from backend.storage.database import SQLiteDatabase, sqlite_database


class DocumentRepository:
    def __init__(self, table: str, database: SQLiteDatabase | None = None) -> None:
        self.table = table
        self.database = database or sqlite_database

    def save(self, key: str, payload: dict[str, Any]) -> None:
        self.database.put(self.table, key, payload, datetime.now(timezone.utc).isoformat())

    def list(self) -> list[dict[str, Any]]:
        return self.database.list(self.table)


class FailureRepository(DocumentRepository):
    def __init__(self, database: SQLiteDatabase | None = None) -> None: super().__init__("failures", database)

class LearningProposalRepository(DocumentRepository):
    def __init__(self, database: SQLiteDatabase | None = None) -> None: super().__init__("proposals", database)

class ExperimentRepository(DocumentRepository):
    def __init__(self, database: SQLiteDatabase | None = None) -> None: super().__init__("experiments", database)

class RunMetricsRepository(DocumentRepository):
    def __init__(self, database: SQLiteDatabase | None = None) -> None: super().__init__("run_metrics", database)

class CalibrationObservationRepository(DocumentRepository):
    def __init__(self, database: SQLiteDatabase | None = None) -> None: super().__init__("calibration_observations", database)

class PolicyRepository:
    def __init__(self, database: SQLiteDatabase | None = None) -> None:
        self.database = database or sqlite_database

    def save(self, version_id: str, payload: dict[str, Any], status: str = "ACTIVE", parent_id: str | None = None) -> None:
        with self.database.connect() as connection:
            connection.execute("INSERT OR REPLACE INTO policy_versions (id, parent_id, status, payload, created_at) VALUES (?, ?, ?, ?, ?)", (version_id, parent_id, status, __import__("json").dumps(payload, default=str), datetime.now(timezone.utc).isoformat()))

    def list(self) -> list[dict[str, Any]]:
        with self.database.connect() as connection:
            import json
            return [{**json.loads(row["payload"]), "status": row["status"], "version_id": row["id"]} for row in connection.execute("SELECT * FROM policy_versions ORDER BY created_at")]

class ApprovalRepository(DocumentRepository):
    def __init__(self, database: SQLiteDatabase | None = None) -> None:
        self.database = database or sqlite_database

    def save(self, key: str, payload: dict[str, Any]) -> None:
        self.database.audit(payload.get("event_type", "AUDIT"), payload, key, datetime.now(timezone.utc).isoformat())

    def list(self) -> list[dict[str, Any]]:
        return self.database.list("audit_events")
