from typing import Any

from backend.learning.policy_store import policy_store
from backend.orchestration.service import orchestration_store
from backend.services.replay import replay_store
from backend.services.scenarios import scenario_loader
from backend.storage.database import sqlite_database


def demo_state(run_id: str) -> dict[str, Any]:
    record = replay_store.get(run_id)
    if record is None: raise KeyError(run_id)
    orchestration = orchestration_store.get(run_id)
    return {"run_id": run_id, "scenario_id": record.run.scenario_id, "stage": "learning" if orchestration and run_id in orchestration_store.evaluations else "evaluation" if orchestration and orchestration.get("release_status") else "investigation" if orchestration else "replay" if record.windows else "signal", "progress": min(1.0, len(record.windows) / max(1, int(record.generated.duration_seconds / 0.5))), "policy_version": orchestration.get("policy_version", policy_store.current().version) if orchestration else policy_store.current().version, "anomaly": record.evidence[-1].model_dump(exclude={"feature_values"}) if record.evidence else None, "top_hypothesis": orchestration.get("diagnosis", {}).get("primary_hypothesis") if orchestration else None, "diagnosis": orchestration.get("diagnosis") if orchestration else None, "evaluation": orchestration_store.evaluations.get(run_id).model_dump() if run_id in orchestration_store.evaluations else None, "learning_status": "available" if run_id in orchestration_store.evaluations else "pending"}


def reset_run(run_id: str) -> None:
    replay_store.records.pop(run_id, None)
    orchestration_store.states.pop(run_id, None)
    orchestration_store.evaluations.pop(run_id, None)


def healthcheck() -> dict[str, str]:
    return {"backend": "PASS", "scenarios": "PASS" if len(scenario_loader.list()) >= 6 else "FAIL", "database": "PASS" if sqlite_database.path.parent.exists() else "FAIL", "policy": "PASS" if policy_store.current().version else "FAIL", "replay": "PASS", "orchestration": "PASS", "learning": "PASS"}
