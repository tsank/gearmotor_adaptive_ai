from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)


def test_demo_health_and_bank_run_state() -> None:
    health = client.get("/demo/health")
    assert health.status_code == 200
    assert all(value == "PASS" for value in health.json().values())
    run = client.post("/demo/run", json={"scenario_id": "SCN-002"})
    assert run.status_code == 200
    state = client.get(f"/demo/{run.json()["run_id"]}/state")
    assert state.status_code == 200
    assert "samples" not in state.text and "hidden_ground_truth" not in state.text


def test_unknown_jury_run_and_reset() -> None:
    run = client.post("/demo/run", json={"jury_scenario": "The gearbox sounds strange and the evidence is missing."})
    assert run.status_code == 200
    run_id = run.json()["run_id"]
    assert client.post(f"/demo/{run_id}/reset").json()["status"] == "reset"
    assert client.get(f"/demo/{run_id}/state").status_code == 404


def test_new_scenario_text_shapes_generated_signal() -> None:
    text = "Strong vibration after coupling replacement with rising current and metallic gearbox noise."
    run = client.post("/demo/run", json={"jury_scenario": text})
    assert run.status_code == 200
    scenario = client.get(f"/scenarios/{run.json()['scenario_id']}").json()
    assert scenario["hidden_ground_truth"] == "unresolved"
    assert scenario["metadata"]["signal_profile"] == "post_maintenance_misalignment"
    replay = client.post(f"/runs/{run.json()['run_id']}/replay")
    assert replay.status_code == 200
    evidence = client.get(f"/runs/{run.json()['run_id']}/diagnostic-evidence").json()
    assert any(item["anomaly_detected"] for item in evidence)


def test_bearing_text_does_not_become_lubrication_profile() -> None:
    text = "The drive-end bearing produces strong impact-like vibration and rising housing temperature. There has been no recent lubrication change."
    run = client.post("/demo/run", json={"jury_scenario": text})
    assert run.status_code == 200
    scenario = client.get(f"/scenarios/{run.json()['scenario_id']}").json()
    assert scenario["metadata"]["signal_profile"] == "bearing_failure"
    replay = client.post(f"/runs/{run.json()['run_id']}/replay")
    assert replay.status_code == 200
    temperature = replay.json()["windows"][-1]["telemetry"]["temperature"]
    assert temperature[-1] > temperature[0]


def test_different_new_scenario_text_gets_different_seed() -> None:
    first = client.post("/demo/run", json={"jury_scenario": "Strong bearing vibration under load."}).json()
    second = client.post("/demo/run", json={"jury_scenario": "Strong bearing vibration at high speed."}).json()
    first_scenario = client.get(f"/scenarios/{first['scenario_id']}").json()
    second_scenario = client.get(f"/scenarios/{second['scenario_id']}").json()
    assert first_scenario["scenario_id"] != second_scenario["scenario_id"]
    assert first_scenario["random_seed"] != second_scenario["random_seed"]
