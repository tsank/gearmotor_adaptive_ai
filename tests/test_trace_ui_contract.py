from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)


def run_scenario(scenario_id: str) -> str:
    run_id = client.post("/signals/generate", json={"scenario_id": scenario_id, "sampling_rate_hz": 12800, "duration_seconds": 1}).json()["run_id"]
    client.post(f"/runs/{run_id}/replay")
    client.post(f"/runs/{run_id}/investigate")
    return run_id


def test_trace_contains_pipeline_and_selective_statuses() -> None:
    run_id = run_scenario("SCN-002")
    trace = client.get(f"/runs/{run_id}/trace")
    assert trace.status_code == 200
    names = {item["node_name"] for item in trace.json()}
    assert {"LF Signal Generator", "HF Burst Generator", "Edge Signal Processor", "Anomaly Detection", "Closure", "Diagnosis Generation", "Action Recommendation", "Evaluation"} <= names
    assert any(item["status"] == "SKIPPED" for item in trace.json())
    assert all("samples" not in str(item) for item in trace.json())


def test_missing_hf_trace_is_unavailable_and_lf_remains_visible() -> None:
    run_id = run_scenario("SCN-005")
    trace = client.get(f"/runs/{run_id}/trace").json()
    assert any(item["node_name"] == "HF Burst Generator" and item["status"] == "UNAVAILABLE" for item in trace)
    assert any(item["node_name"] == "LF Signal Generator" and item["status"] == "EXECUTED" for item in trace)
