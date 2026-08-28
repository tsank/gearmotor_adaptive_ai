from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)


def replay(scenario_id: str):
    generated = client.post("/signals/generate", json={"scenario_id": scenario_id, "sampling_rate_hz": 12800, "duration_seconds": 2}).json()
    run_id = generated["run_id"]
    client.post(f"/runs/{run_id}/replay")
    return run_id


def test_shift_left_has_health_forecasts_and_change_points():
    run_id = replay("SCN-003")
    result = client.get(f"/runs/{run_id}/shift-left")
    assert result.status_code == 200
    body = result.json()
    assert 0 <= body["health_index"] <= 100
    assert len(body["forecasts"]) == 4
    assert all("lower_interval" in item and "upper_interval" in item for item in body["forecasts"])
    assert body["change_points"]
    assert body["hf_trigger_mode"] in {"scheduled", "unavailable"}


def test_shift_left_preserves_missing_evidence():
    run_id = replay("SCN-005")
    body = client.get(f"/runs/{run_id}/shift-left").json()
    assert body["evidence_sufficiency_status"] == "INSUFFICIENT"
    assert body["hf_trigger_mode"] == "unavailable"
    assert body["intervention_horizon"] is None
    assert body["missing_evidence"]


def test_jury_run_has_shift_left_output():
    demo = client.post("/demo/run", json={"jury_scenario": "Intermittent vibration after maintenance under high load."}).json()
    run_id = demo["run_id"]
    client.post(f"/runs/{run_id}/replay")
    result = client.get(f"/runs/{run_id}/shift-left")
    assert result.status_code == 200
    assert result.json()["forecasts"]
