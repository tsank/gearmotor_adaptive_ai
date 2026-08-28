from backend.learning.service import LearningService
from backend.models.learning import LearningProposal


def test_failure_layer_mapping_and_proposal() -> None:
    service = LearningService()
    record = service.failures
    assert service._learning_action("L2") == "Adjust workflow preference for this context"
    assert service._likely_cause("OVER_RETRIEVAL")


def test_proposal_requires_validation_and_approval(tmp_path) -> None:
    assert LearningProposal( proposal_id="p", failure_ids=["f"], learning_layer="L2", proposal_type="WORKFLOW_POLICY_UPDATE", context_signature="x", current_policy={}, proposed_policy={}, reason="test", expected_benefit="less cost", risk="regression").approval_status == "PROPOSED"
