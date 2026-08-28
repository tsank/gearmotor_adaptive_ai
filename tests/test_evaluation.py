from backend.evaluation import RunEvaluator


def test_evaluator_is_separate_and_scores_known_scenario() -> None:
    state = {"run_id": "r", "scenario_id": "SCN-002", "closure_status": "READY_FOR_DIAGNOSIS", "diagnosis": {"primary_hypothesis": "Coupling misalignment", "primary_confidence": .7}, "recommended_actions": [{"action_type": "INSPECTION"}], "evidence_sufficiency": {"score": .9}, "evidence_requested": ["maintenance_history"], "final_critic": {"status": "PASS"}, "termination_reason": "ready"}
    result = RunEvaluator().evaluate(state)
    assert result.diagnosis_correct is True
    assert result.overall_score > .5
    assert "hidden_ground_truth" not in result.model_dump()


def test_jury_evaluation_has_no_fabricated_correctness() -> None:
    state = {"run_id": "jury", "scenario_id": "jury", "closure_status": "NOVEL_OR_UNRESOLVED", "diagnosis": {"primary_hypothesis": "Unknown / novel condition", "primary_confidence": .3}, "recommended_actions": [{"action_type": "ESCALATION"}], "evidence_sufficiency": {"score": .2}, "evidence_requested": [], "final_critic": {"status": "PASS"}, "termination_reason": "unknown"}
    result = RunEvaluator().evaluate(state)
    assert result.diagnosis_correct is None
    assert result.correct_abstention is True
