from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)


def test_generate_and_replay_contract_does_not_return_raw_signal() -> None:
    generated = client.post("/signals/generate", json={"scenario_id": "SCN-001", "sampling_rate_hz": 800, "duration_seconds": 2})
    assert generated.status_code == 200
    body = generated.json()
    assert body["sample_count"] == 1600
    assert "vibration" not in body
    run_id = body["run_id"]
    replay = client.post(f"/runs/{run_id}/replay", json={"window_seconds": 1, "step_seconds": 0.5})
    assert replay.status_code == 200
    assert len(replay.json()["windows"]) == 3
    assert len(replay.json()["windows"][0]["waveform_ds"]) <= 1000
    assert "samples" not in replay.json()["windows"][0]


def test_features_and_summary_endpoints() -> None:
    generated = client.post("/signals/generate", json={"scenario_id": "SCN-004", "sampling_rate_hz": 800, "duration_seconds": 1}).json()
    run_id = generated["run_id"]
    client.post(f"/runs/{run_id}/replay")
    features = client.get(f"/runs/{run_id}/features")
    summary = client.get(f"/runs/{run_id}/signal-summary")
    assert features.status_code == 200
    assert features.json()[0]["features"]["window_id"] == 0
    assert summary.json()["sample_count"] == 800
