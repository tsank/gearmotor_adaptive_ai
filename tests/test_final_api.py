from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)


def run_scenario(scenario_id: str) -> str:
    run_id = client.post("/signals/generate", json={"scenario_id": scenario_id, "sampling_rate_hz": 12800, "duration_seconds": 1}).json()["run_id"]
    client.post(f"/runs/{run_id}/replay")
    assert client.post(f"/runs/{run_id}/investigate").status_code == 200
    return run_id


def test_final_endpoints_and_evaluation() -> None:
    run_id = run_scenario("SCN-002")
    diagnosis = client.get(f"/runs/{run_id}/diagnosis").json()
    action = client.get(f"/runs/{run_id}/actions").json()[0]
    critic = client.get(f"/runs/{run_id}/final-critic").json()
    final = client.get(f"/runs/{run_id}/final-result").json()
    evaluation = client.post(f"/runs/{run_id}/evaluate")
    assert diagnosis["primary_hypothesis"] == "Coupling misalignment"
    assert action["action_type"] == "INSPECTION"
    assert critic["status"] in {"PASS", "WARN", "BLOCK"}
    assert final["release_status"] in {"APPROVED", "APPROVED_WITH_WARNING", "REVIEW_REQUIRED", "ABSTAIN"}
    assert evaluation.status_code == 200
    assert client.get(f"/runs/{run_id}/evaluation").json()["diagnosis_correct"] is True


def test_sensor_fault_is_conservative() -> None:
    run_id = run_scenario("SCN-004")
    action = client.get(f"/runs/{run_id}/actions").json()[0]
    assert action["action_type"] in {"DATA_ACQUISITION", "DIAGNOSTIC", "ESCALATION"}
    assert "replacement" not in action["description"].lower()


def test_missing_evidence_releases_abstention() -> None:
    run_id = run_scenario("SCN-005")
    final = client.get(f"/runs/{run_id}/final-result").json()
    assert final["diagnosis"]["diagnosis_status"] == "INSUFFICIENT_EVIDENCE"
    assert final["release_status"] == "ABSTAIN"
    assert final["actions"][0]["action_type"] == "DATA_ACQUISITION"
    assert "hidden_ground_truth" not in client.get(f"/runs/{run_id}/final-result").text
