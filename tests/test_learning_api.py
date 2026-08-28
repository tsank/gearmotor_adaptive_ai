from fastapi.testclient import TestClient

from backend.main import app
from backend.learning.service import learning_service
from backend.models.learning import FailureRecord, LearningProposal

client = TestClient(app)


def test_failure_analysis_and_proposal_lifecycle() -> None:
    generated = client.post("/signals/generate", json={"scenario_id": "SCN-005", "sampling_rate_hz": 12800, "duration_seconds": 1}).json()
    run_id = generated["run_id"]
    client.post(f"/runs/{run_id}/replay")
    client.post(f"/runs/{run_id}/investigate")
    failure = client.post(f"/learning/analyze/{run_id}")
    assert failure.status_code == 200
    record = failure.json()
    assert record["failure_type"] in {"EVIDENCE_FAILURE", "NO_FAILURE"}
    proposal = client.post(f"/learning/proposals/from-failure/{record["failure_id"]}")
    assert proposal.status_code == 200
    assert proposal.json()["approval_status"] == "PROPOSED"
    assert client.get("/learning/failures").status_code == 200
    assert client.get("/learning/policy/history").json()


def test_l3_and_l4_are_proposal_only() -> None:
    proposal = LearningProposal(proposal_id="proposal-only", failure_ids=["f"], learning_layer="L4", proposal_type="NEW_CAPABILITY_REQUIRED", context_signature="unknown", current_policy={}, proposed_policy={}, reason="missing tool", expected_benefit="coverage", risk="architecture change", approval_status="APPROVED")
    learning_service.proposals[proposal.proposal_id] = proposal
    try:
        learning_service.apply(proposal.proposal_id)
    except ValueError as error:
        assert "review-only" in str(error)
    else:
        raise AssertionError("L4 proposal was applied")
