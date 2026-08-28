from fastapi.testclient import TestClient

from backend.main import app
from backend.models.scenario import ScenarioDefinition
from backend.services.scenarios import ScenarioLoader

client = TestClient(app)


def test_health_endpoint() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_scenario_loading() -> None:
    response = client.get("/scenarios")
    assert response.status_code == 200
    assert len(response.json()) >= 6


def test_scenario_validation() -> None:
    scenario = ScenarioDefinition.model_validate(client.get("/scenarios").json()[0])
    assert scenario.random_seed > 0


def test_get_scenarios() -> None:
    scenario_ids = {scenario["scenario_id"] for scenario in client.get("/scenarios").json()}
    assert scenario_ids == {"SCN-001", "SCN-002", "SCN-003", "SCN-004", "SCN-005", "SCN-006"}


def test_get_scenario_by_id() -> None:
    response = client.get("/scenarios/SCN-004")
    assert response.status_code == 200
    assert response.json()["title"] == "Faulty vibration sensor"


def test_missing_scenario_returns_404() -> None:
    assert client.get("/scenarios/unknown").status_code == 404
