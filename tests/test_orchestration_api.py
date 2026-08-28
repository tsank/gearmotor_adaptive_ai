from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)


def make_run(scenario_id: str) -> str:
    generated = client.post("/signals/generate", json={"scenario_id": scenario_id, "sampling_rate_hz": 12800, "duration_seconds": 1}).json()
    run_id = generated["run_id"]
    assert client.post(f"/runs/{run_id}/replay").status_code == 200
    assert client.post(f"/runs/{run_id}/investigate").status_code == 200
    return run_id


def test_misalignment_execution_trace_and_selective_evidence() -> None:
    run_id = make_run("SCN-002")
    state = client.get(f"/runs/{run_id}/orchestration-state").json()
    assert state["closure_status"] == "READY_FOR_DIAGNOSIS"
    assert state["evidence_requested"] == ["maintenance_history"]
    assert state["hypotheses"][0]["current_confidence"] > state["hypotheses"][1]["current_confidence"]
    assert "root_cause" not in str(state) and "hidden_ground_truth" not in str(state)
    assert client.get(f"/runs/{run_id}/critic-findings").status_code == 200


def test_missing_evidence_abstains() -> None:
    run_id = make_run("SCN-005")
    summary = client.get(f"/runs/{run_id}/orchestration-summary").json()
    assert summary["closure_status"] in {"INSUFFICIENT_EVIDENCE", "NOVEL_OR_UNRESOLVED"}
    assert summary["metrics"]["evidence_sources_unavailable"] > 0


def test_jury_unknown_compact_evidence_is_supported() -> None:
    payload = {"run_id": "jury-run", "scenario_id": "jury", "diagnostic_evidence": [{"run_id": "jury-run", "window_id": 1, "anomaly_detected": True, "anomaly_family": "UNKNOWN_ANOMALY", "severity": .7, "feature_values": {"rms": .8}, "signal_quality": {"status": "GOOD"}, "confidence": .3, "missing_evidence": ["maintenance_history"]}]}
    response = client.post("/orchestration/investigate", json=payload)
    assert response.status_code == 200
    assert response.json()["closure_status"] == "NOVEL_OR_UNRESOLVED"
    assert "hidden_ground_truth" not in response.text