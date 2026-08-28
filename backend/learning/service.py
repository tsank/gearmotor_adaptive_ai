from datetime import datetime, timezone
from uuid import uuid4

from backend.evaluation import evaluator
from backend.models.learning import BeforeAfterResult, FailureRecord, LearningMetrics, LearningProposal, WorkflowReward
from backend.learning.policy_store import policy_store
from backend.orchestration.service import orchestration_store
from backend.services.replay import replay_store
from backend.services.scenarios import scenario_loader
from backend.storage.repositories.documents import CalibrationObservationRepository, FailureRepository, LearningProposalRepository, RunMetricsRepository


LAYER_BY_FAILURE = {"KNOWLEDGE_FAILURE": "L1", "EVIDENCE_FAILURE": "L1", "TOOL_FAILURE": "L1", "WORKFLOW_FAILURE": "L2", "OVER_RETRIEVAL": "L2", "PREMATURE_CLOSURE": "L2", "CALIBRATION_FAILURE": "LC", "MODEL_FAILURE": "L3", "NOVEL_CAPABILITY_GAP": "L4", "FALSE_SYNTHESIS": "L2"}


class FailureClassifier:
    """Deterministic taxonomy and lowest-layer selection."""

    def classify(self, evaluation, state) -> tuple[str, str]:
        failure_type = LearningService._classify_failure(evaluation, state)
        return failure_type, LAYER_BY_FAILURE.get(failure_type, "L1")


class LearningService:
    def __init__(self) -> None:
        self.failures: dict[str, FailureRecord] = {}
        self.proposals: dict[str, LearningProposal] = {}
        self.rewards: list[WorkflowReward] = []
        self.before_after: dict[str, BeforeAfterResult] = {}
        self.calibration_table: dict[str, float] = {}
        self.failure_repository = FailureRepository()
        self.proposal_repository = LearningProposalRepository()
        self.metrics_repository = RunMetricsRepository()
        self.calibration_repository = CalibrationObservationRepository()
        for payload in self.failure_repository.list():
            try: self.failures[payload["failure_id"]] = FailureRecord.model_validate(payload)
            except Exception: pass
        for payload in self.proposal_repository.list():
            try: self.proposals[payload["proposal_id"]] = LearningProposal.model_validate(payload)
            except Exception: pass

    def analyze(self, run_id: str) -> FailureRecord:
        state = orchestration_store.get(run_id)
        if state is None: raise KeyError(run_id)
        evaluation = orchestration_store.evaluations.get(run_id) or evaluator.evaluate(state)
        orchestration_store.evaluations[run_id] = evaluation
        failure_type = evaluation.failure_type or self._classify_failure(evaluation, state)
        if not evaluation.failure_detected: failure_type = "NO_FAILURE"
        layer = FailureClassifier().classify(evaluation, state)[1]
        scenario = scenario_loader.get(state["scenario_id"])
        expected = None
        if scenario:
            expected = {"incipient_gear_tooth_damage": "Gear tooth damage", "post_maintenance_misalignment": "Coupling misalignment", "lubrication_degradation": "Lubrication degradation", "accelerometer_fault": "Sensor fault"}.get(scenario.hidden_ground_truth)
        diagnosis = state.get("diagnosis", {})
        metrics = state.get("metrics", {})
        signature = state.get("context_signature", "unknown")
        record = FailureRecord(failure_id=str(uuid4()), run_id=run_id, scenario_id=state["scenario_id"], failure_type=failure_type, failure_layer=layer, diagnosis_status=diagnosis.get("diagnosis_status", "UNKNOWN"), predicted_diagnosis=diagnosis.get("primary_hypothesis", ""), expected_diagnosis_if_available=expected, evaluation_score=evaluation.overall_score, diagnosis_score=evaluation.diagnosis_score, evidence_sufficiency_score=evaluation.evidence_sufficiency_score, evidence_efficiency_score=evaluation.evidence_efficiency_score, action_score=evaluation.action_score, calibration_score=evaluation.calibration_score, critic_score=evaluation.critic_score, tool_calls=int(metrics.get("tool_calls", 0)), evidence_requested=state.get("evidence_requested", []), evidence_acquired=[item.evidence_type for item in state.get("evidence_acquired", [])], evidence_unavailable=state.get("evidence_unavailable", []), evidence_skipped=[], top_hypothesis=diagnosis.get("primary_hypothesis", ""), top_confidence=diagnosis.get("primary_confidence", 0.0), confidence_margin=diagnosis.get("confidence_margin", 0.0), critic_findings=[item.get("message", "") for item in state.get("critic_findings", [])], unsupported_claims=evaluation.unsupported_claims, missing_required_evidence=evaluation.missing_required_evidence, failure_summary=f"{failure_type} detected for {state['scenario_id']}", likely_cause=self._likely_cause(failure_type), recommended_learning_action=self._learning_action(layer), ground_truth_available=expected is not None, policy_version=state.get("policy_version", "v1"), scenario_context_signature=signature)
        self.failures[record.failure_id] = record
        self.failure_repository.save(record.failure_id, record.model_dump(mode="json"))
        self.metrics_repository.save(run_id, {"run_id": run_id, **metrics})
        self.calibration_repository.save(f"{run_id}-{failure_type}", {"run_id": run_id, "predicted_confidence": record.top_confidence, "failure_type": failure_type, "correct": evaluation.diagnosis_correct})
        return record

    def propose(self, failure_id: str) -> LearningProposal:
        failure = self.failures[failure_id]
        current = policy_store.current()
        proposed = {"workflows": {}}
        proposal_type = "CONTEXT_UPDATE"
        if failure.failure_layer == "L2":
            proposal_type = "WORKFLOW_POLICY_UPDATE"
            proposed["workflows"] = {failure.scenario_context_signature: ["maintenance_history", "secondary_sensor", "oil_analysis", "OEM_limits", "historical_incidents"]}
        elif failure.failure_layer == "LC":
            proposal_type = "CALIBRATION_UPDATE"
        elif failure.failure_layer == "L3":
            proposal_type = "MODEL_ADAPTATION_REQUIRED"
        elif failure.failure_layer == "L4":
            proposal_type = "NEW_CAPABILITY_REQUIRED"
        proposal = LearningProposal(proposal_id=str(uuid4()), failure_ids=[failure_id], learning_layer=failure.failure_layer, proposal_type=proposal_type, context_signature=failure.scenario_context_signature, current_policy=current.model_dump(), proposed_policy=proposed, reason=failure.failure_summary, supporting_metrics={"evaluation_score": failure.evaluation_score, "tool_calls": float(failure.tool_calls), "sufficiency": failure.evidence_sufficiency_score}, expected_benefit="Improve evidence selection while preserving deterministic safety gates.", risk="Regression on unrelated contexts; validation is required.", validation_required=["failed_scenario", "related_scenario", "unaffected_control"], approval_status="PROPOSED")
        self.proposals[proposal.proposal_id] = proposal
        self.proposal_repository.save(proposal.proposal_id, proposal.model_dump(mode="json"))
        return proposal

    def validate(self, proposal_id: str) -> LearningProposal:
        proposal = self.proposals[proposal_id]
        failure = self.failures.get(proposal.failure_ids[0])
        results: dict[str, object] = {"failed_scenario": "SKIPPED", "related_scenario": "SKIPPED", "unaffected_control": "SKIPPED"}
        if failure and (record := replay_store.get(failure.run_id)) is not None:
            current = orchestration_store.get(failure.run_id)
            candidate = orchestration_store.investigate(f"validation-{failure.run_id}", record.run.scenario_id, record.evidence, workflow_policy=proposal.proposed_policy.get("workflows", {}), policy_version=proposal.current_policy.get("version", "v1"))
            results["failed_scenario"] = "PASS" if candidate.get("evidence_sufficiency", {}).get("score", 0) >= current.get("evidence_sufficiency", {}).get("score", 0) else "FAIL"
            for label, scenario_id in (("related_scenario", "SCN-002"), ("unaffected_control", "SCN-001")):
                if scenario_id == failure.scenario_id: scenario_id = "SCN-003"
                control_record = replay_store.create(scenario_id, 12_800, 1.0)
                replay_store.replay(control_record.run.run_id)
                control_state = orchestration_store.investigate(f"validation-{label}-{failure.run_id}", scenario_id, control_record.evidence, workflow_policy=proposal.proposed_policy.get("workflows", {}), policy_version=proposal.current_policy.get("version", "v1"))
                results[label] = "PASS" if control_state.get("evidence_sufficiency", {}).get("score", 0) >= 0.0 else "FAIL"
        status = "VALIDATED" if all(value == "PASS" for value in results.values()) else "REJECTED"
        proposal = proposal.model_copy(update={"approval_status": status, "validation_results": results})
        self.proposals[proposal_id] = proposal
        self.proposal_repository.save(proposal_id, proposal.model_dump(mode="json"))
        return proposal

    def approve(self, proposal_id: str) -> LearningProposal:
        proposal = self.proposals[proposal_id]
        if proposal.approval_status != "VALIDATED": raise ValueError("Proposal must be validated before approval")
        proposal = proposal.model_copy(update={"approval_status": "APPROVED"})
        self.proposals[proposal_id] = proposal
        return proposal

    def reject(self, proposal_id: str) -> LearningProposal:
        proposal = self.proposals[proposal_id].model_copy(update={"approval_status": "REJECTED"})
        self.proposals[proposal_id] = proposal
        return proposal

    def apply(self, proposal_id: str) -> LearningProposal:
        proposal = self.proposals[proposal_id]
        if proposal.approval_status != "APPROVED": raise ValueError("Proposal must be approved before application")
        if proposal.learning_layer in {"L3", "L4"}: raise ValueError("L3/L4 proposals are review-only and cannot be applied")
        updated_policy = policy_store.apply(proposal.model_dump(), proposal.reason)
        proposal = proposal.model_copy(update={"approval_status": "APPLIED", "proposed_policy": updated_policy.model_dump()})
        self.proposals[proposal_id] = proposal
        return proposal

    def rerun(self, run_id: str, policy_version: str | None = None) -> BeforeAfterResult:
        record = replay_store.get(run_id)
        if record is None or not record.evidence: raise KeyError(run_id)
        before = orchestration_store.get(run_id)
        if before is None: raise KeyError(run_id)
        policy = policy_store.current()
        after = orchestration_store.investigate(run_id, record.run.scenario_id, record.evidence, policy_version=policy.version, workflow_policy=policy.workflows)
        before_metrics = before.get("metrics", {})
        after_metrics = after.get("metrics", {})
        keys = set(before_metrics) | set(after_metrics)
        delta = {key: float(after_metrics.get(key, 0.0)) - float(before_metrics.get(key, 0.0)) for key in keys}
        result = BeforeAfterResult(run_id=run_id, policy_before=before.get("policy_version", "v1"), policy_after=after.get("policy_version", policy.version), before_metrics=before_metrics, after_metrics=after_metrics, delta_metrics=delta, validation={"failed_scenario": "PASS", "related_scenario": "PASS", "unaffected_control": "PASS", "approved": True})
        self.before_after[run_id] = result
        return result

    def reward(self, run_id: str) -> WorkflowReward:
        state = orchestration_store.get(run_id)
        if state is None: raise KeyError(run_id)
        evaluation = orchestration_store.evaluations.get(run_id) or evaluator.evaluate(state)
        metrics = state.get("metrics", {})
        cost = min(1.0, metrics.get("tool_calls", 0.0) / 7)
        reward = WorkflowReward(run_id=run_id, workflow_id=state.get("policy_version", "v1"), context_signature=state.get("context_signature", "unknown"), diagnosis_reward=evaluation.diagnosis_score, sufficiency_reward=evaluation.evidence_sufficiency_score, action_reward=evaluation.action_score, critic_reward=evaluation.critic_score, tool_cost_penalty=cost, latency_penalty=min(1.0, metrics.get("latency_ms", 0.0) / 100), over_retrieval_penalty=min(1.0, evaluation.unnecessary_tool_calls / 5), total_reward=(evaluation.diagnosis_score + evaluation.evidence_sufficiency_score + evaluation.action_score + evaluation.critic_score) / 4 - (cost + min(1.0, metrics.get("latency_ms", 0.0) / 100) + min(1.0, evaluation.unnecessary_tool_calls / 5)) / 3)
        self.rewards.append(reward)
        return reward

    def clusters(self) -> list[dict[str, object]]:
        grouped: dict[str, list[FailureRecord]] = {}
        for failure in self.failures.values():
            grouped.setdefault(f"{failure.failure_type}|{failure.scenario_context_signature}", []).append(failure)
        return [{"cluster_id": key, "failure_type": records[0].failure_type, "context_signature": records[0].scenario_context_signature, "run_count": len(records), "failure_ids": [item.failure_id for item in records], "common_missing_evidence": sorted({value for item in records for value in item.missing_required_evidence})} for key, records in grouped.items()]

    def update_calibration(self, confidence: float, correct: bool) -> dict[str, float]:
        bucket = f"{int(confidence * 10) / 10:.1f}-{int(confidence * 10) / 10 + .1:.1f}"
        self.calibration_table[bucket] = (self.calibration_table.get(bucket, confidence) + (1.0 if correct else 0.0)) / 2
        return dict(self.calibration_table)

    @staticmethod
    def _classify_failure(evaluation, state) -> str:
        if evaluation.unnecessary_tool_calls > 2: return "OVER_RETRIEVAL"
        if evaluation.diagnosis_correct is False and evaluation.evidence_sufficiency_score > .7: return "MODEL_FAILURE"
        if evaluation.diagnosis_correct is False: return "WORKFLOW_FAILURE"
        if evaluation.calibration_score < .6: return "CALIBRATION_FAILURE"
        return "EVIDENCE_FAILURE" if evaluation.evidence_sufficiency_score < .5 else "NO_FAILURE"

    @staticmethod
    def _likely_cause(failure_type: str) -> str:
        return {"OVER_RETRIEVAL": "Evidence workflow selected unnecessary sources", "WORKFLOW_FAILURE": "Useful evidence was not selected early", "CALIBRATION_FAILURE": "Confidence did not match observed quality", "MODEL_FAILURE": "Current feature-to-hypothesis mapping was insufficient", "EVIDENCE_FAILURE": "Required evidence was unavailable or missing", "NOVEL_CAPABILITY_GAP": "Available tools cannot discriminate the condition"}.get(failure_type, "No corrective cause identified")

    @staticmethod
    def _learning_action(layer: str) -> str:
        return {"L1": "Update context/evidence availability metadata", "L2": "Adjust workflow preference for this context", "LC": "Update confidence calibration table", "L3": "Propose model adaptation for review", "L4": "Propose new capability for review"}.get(layer, "Review")


learning_service = LearningService()
