from fastapi.testclient import TestClient

from backend.main import app
from backend.orchestration.nodes import final_critic

client = TestClient(app)


def test_final_critic_blocks_unsafe_action() -> None:
    result = final_critic({"diagnosis": {"diagnosis_status": "INSUFFICIENT_EVIDENCE", "missing_evidence": ["oil_analysis"]}, "recommended_actions": [{"action_type": "MAINTENANCE"}], "node_status": {}})
    assert result["final_critic"]["status"] == "BLOCK"


def test_all_scenario_bank_final_outputs_are_conservative() -> None:
    expected = {
        "SCN-001": ("Gear tooth damage", "INSPECTION"),
        "SCN-002": ("Coupling misalignment", "INSPECTION"),
        "SCN-003": ("Lubrication degradation", "MAINTENANCE"),
        "SCN-004": ("DIAGNOSTIC", "DIAGNOSTIC"),
        "SCN-005": ("Unknown / novel condition", "DATA_ACQUISITION"),
    }
    for scenario_id, (expected_text, action_type) in expected.items():
        generated = client.post("/signals/generate", json={"scenario_id": scenario_id, "sampling_rate_hz": 12800, "duration_seconds": 1}).json()
        run_id = generated["run_id"]
        client.post(f"/runs/{run_id}/replay")
        assert client.post(f"/runs/{run_id}/investigate").status_code == 200
        final = client.get(f"/runs/{run_id}/final-result").json()
        assert expected_text.lower() in final["diagnosis"]["primary_hypothesis"].lower() or expected_text == final["actions"][0]["action_type"]
        assert final["actions"][0]["action_type"] == action_type
        assert "hidden_ground_truth" not in client.get(f"/runs/{run_id}/final-result").text
