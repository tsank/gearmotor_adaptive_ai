from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)


def replay(scenario_id: str) -> str:
    run_id = client.post("/signals/generate", json={"scenario_id": scenario_id, "sampling_rate_hz": 12800, "duration_seconds": 1}).json()["run_id"]
    assert client.post(f"/runs/{run_id}/replay").status_code == 200
    return run_id


def test_all_scenarios_produce_expected_coarse_behavior() -> None:
    expected = {"SCN-001": "GEAR_MESH_ANOMALY", "SCN-002": "MISALIGNMENT_PATTERN", "SCN-003": "LUBRICATION_DEGRADATION_PATTERN", "SCN-004": "SIGNAL_QUALITY_ANOMALY", "SCN-006": "BEARING_FAILURE_PATTERN"}
    for scenario_id, family in expected.items():
        run_id = replay(scenario_id)
        families = {item["anomaly_family"] for item in client.get(f"/runs/{run_id}/anomalies").json()}
        assert family in families
    missing_run = replay("SCN-005")
    evidence = client.get(f"/runs/{missing_run}/diagnostic-evidence").json()
    assert evidence[0]["missing_evidence"] == ["maintenance_history", "vibration_hf", "oil_analysis"]
    assert evidence[0]["confidence"] < 0.85


def test_anomaly_endpoints_and_baseline_are_compact() -> None:
    run_id = replay("SCN-001")
    assert client.get(f"/runs/{run_id}/anomaly-summary").json()["current_state"] in {"NORMAL", "WATCH", "ANOMALOUS"}
    assert "features" in client.get("/baseline").json()
    response_text = client.get(f"/runs/{run_id}/diagnostic-evidence").text
    assert '"samples":' not in response_text and '"vibration":' not in response_text


def test_websocket_emits_sparse_anomaly_events() -> None:
    run_id = replay("SCN-001")
    with client.websocket_connect(f"/ws/runs/{run_id}") as websocket:
        events = []
        while True:
            try:
                events.append(websocket.receive_json())
            except Exception:
                break
    anomaly_events = [event for event in events if event["event_type"].startswith("anomaly_")]
    assert anomaly_events
    assert len(anomaly_events) < 5
