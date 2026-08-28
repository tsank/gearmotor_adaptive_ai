"""Evaluator boundary: this module alone may inspect scenario ground truth."""

from backend.models.diagnosis import EvaluationResult
from backend.orchestration.state import OrchestrationState
from backend.services.scenarios import scenario_loader


class RunEvaluator:
    def evaluate(self, state: OrchestrationState) -> EvaluationResult:
        scenario = scenario_loader.get(state["scenario_id"])
        diagnosis = state.get("diagnosis", {})
        actions = state.get("recommended_actions", [])
        closure = state.get("closure_status")
        primary = str(diagnosis.get("primary_hypothesis", "")).lower()
        expected_label = {"incipient_gear_tooth_damage": "gear tooth damage", "post_maintenance_misalignment": "coupling misalignment", "lubrication_degradation": "lubrication degradation", "accelerometer_fault": "sensor fault"}.get(scenario.hidden_ground_truth) if scenario else None
        has_ground_truth = expected_label is not None
        diagnosis_correct = primary == expected_label if has_ground_truth else None
        top_correct = diagnosis_correct
        abstention_statuses = {"INSUFFICIENT_EVIDENCE", "NOVEL_OR_UNRESOLVED", "CONFLICTING_EVIDENCE"}
        correct_abstention = None if has_ground_truth and scenario.hidden_ground_truth not in {"undiscriminated_known_fault"} else closure in abstention_statuses
        sufficiency = float(state.get("evidence_sufficiency", {}).get("score", 0.0))
        requested = len(state.get("evidence_requested", []))
        efficiency = max(0.0, 1.0 - max(0, requested - 2) / 7)
        confidence = float(diagnosis.get("primary_confidence", 0.0))
        calibration = 1.0 - abs(confidence - (1.0 if diagnosis_correct else 0.0)) if diagnosis_correct is not None else 0.7
        critic_status = state.get("final_critic", {}).get("status", "WARN")
        critic_score = {"PASS": 1.0, "WARN": 0.7, "BLOCK": 0.2}.get(critic_status, 0.0)
        action_score = self._action_score(actions, scenario.hidden_ground_truth if scenario else None)
        diagnosis_score = 1.0 if diagnosis_correct else 0.0 if diagnosis_correct is not None else (1.0 if closure in abstention_statuses else 0.5)
        overall = sum((diagnosis_score, sufficiency, efficiency, action_score, calibration, critic_score)) / 6
        failure_type = self._failure_type(diagnosis_correct, closure, requested, state)
        return EvaluationResult(run_id=state["run_id"], scenario_id=state["scenario_id"], diagnosis_correct=diagnosis_correct, top_hypothesis_correct=top_correct, correct_abstention=correct_abstention, diagnosis_score=diagnosis_score, evidence_sufficiency_score=sufficiency, evidence_efficiency_score=efficiency, action_score=action_score, calibration_score=calibration, critic_score=critic_score, unnecessary_tool_calls=max(0, requested - 3), missing_required_evidence=state.get("evidence_sufficiency", {}).get("missing_discriminative_evidence", []), unsupported_claims=[], overall_score=overall, failure_detected=failure_type is not None, failure_type=failure_type, failure_details=[state.get("termination_reason", "")] if failure_type else [])

    @staticmethod
    def _action_score(actions: list[dict[str, object]], ground_truth: str | None) -> float:
        if not actions: return 0.0
        action_type = actions[0].get("action_type")
        if ground_truth == "accelerometer_fault": return 1.0 if action_type in {"DIAGNOSTIC", "DATA_ACQUISITION"} else 0.0
        return 1.0 if action_type in {"INSPECTION", "MAINTENANCE", "DATA_ACQUISITION", "ESCALATION"} else 0.7

    @staticmethod
    def _failure_type(correct: bool | None, closure: str | None, requested: int, state: OrchestrationState) -> str | None:
        if closure in {"INSUFFICIENT_EVIDENCE", "CONFLICTING_EVIDENCE"}: return "EVIDENCE_FAILURE"
        if correct is False: return "KNOWLEDGE_FAILURE"
        if requested > 5: return "OVER_RETRIEVAL"
        if state.get("final_critic", {}).get("status") == "BLOCK": return "PREMATURE_CLOSURE"
        return None


evaluator = RunEvaluator()
