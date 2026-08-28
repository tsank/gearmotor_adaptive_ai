from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect

from backend.models.run import RunRequest, RunState
from backend.models.anomaly import AnomalyEvent
from backend.models.diagnostic import DiagnosticEvidence
from backend.models.diagnosis import DiagnosisResult, EvaluationResult, FinalCriticResult, FinalResult, RecommendedAction
from backend.models.orchestration import OrchestrationRequest
from backend.models.trace import NodeTraceRecord
from backend.models.signal import ReplayRequest, ReplayResponse, SignalGenerateRequest, SignalSummary
from backend.models.shift_left import ShiftLeftSummary
from backend.models.scenario import (
    JuryScenarioInput,
    ScenarioDefinition,
    StructuredScenario,
)
from backend.services.scenarios import scenario_loader
from backend.services.replay import replay_store
from backend.services.anomaly_detection import BaselineRepository
from backend.orchestration.service import orchestration_store
from backend.evaluation import evaluator
from backend.learning.service import learning_service
from backend.learning.policy_store import policy_store
from backend.models.learning import FailureRecord, LearningMetrics, LearningProposal, BeforeAfterResult, PolicyVersion, WorkflowReward
from backend.models.analytics import AuditEvent, BatchRequest, PolicyExperiment
from backend.learning.analytics import learning_analytics
from backend.storage.database import sqlite_database
from backend.services.shift_left import shift_left_analyzer
from backend.demo import demo_state, healthcheck, reset_run
from backend.models.demo import DemoRunRequest

router = APIRouter()


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/demo/health")
def demo_health() -> dict[str, str]: return healthcheck()


@router.get("/demo/{run_id}/state")
def get_demo_state(run_id: str) -> dict[str, object]:
    try: return demo_state(run_id)
    except KeyError as error: raise HTTPException(status_code=404, detail="Demo run not found") from error


@router.post("/demo/{run_id}/reset")
def reset_demo(run_id: str) -> dict[str, str]:
    reset_run(run_id)
    return {"status": "reset", "run_id": run_id}


@router.post("/demo/reset-baseline")
def reset_demo_baseline() -> dict[str, str]:
    policy_store.rollback("v1")
    return {"status": "baseline_restored", "policy_version": policy_store.current().version}


@router.post("/demo/run")
def run_demo(payload: DemoRunRequest) -> dict[str, object]:
    scenario_id = payload.scenario_id
    if payload.jury_scenario:
        generated = scenario_loader.generate(StructuredScenario.from_text(payload.jury_scenario))
        scenario_loader.register(generated)
        scenario_id = generated.scenario_id
    if not scenario_id or scenario_loader.get(scenario_id) is None:
        raise HTTPException(status_code=404, detail="Choose a scenario or provide jury text")
    record = replay_store.create(scenario_id)
    return {"run_id": record.run.run_id, "scenario_id": scenario_id, "policy_version": policy_store.current().version, "demo_speed": payload.demo_speed, "enable_learning": payload.enable_learning}


@router.get("/scenarios", response_model=list[ScenarioDefinition])
def list_scenarios() -> list[ScenarioDefinition]:
    return scenario_loader.list()


@router.get("/scenarios/{scenario_id}", response_model=ScenarioDefinition)
def get_scenario(scenario_id: str) -> ScenarioDefinition:
    scenario = scenario_loader.get(scenario_id)
    if scenario is None:
        raise HTTPException(status_code=404, detail="Scenario not found")
    return scenario


@router.post("/scenario/interpret", response_model=StructuredScenario)
def interpret_scenario(payload: JuryScenarioInput) -> StructuredScenario:
    return StructuredScenario.from_text(payload.text)


@router.post("/scenario/generate", response_model=ScenarioDefinition)
def generate_scenario(payload: StructuredScenario) -> ScenarioDefinition:
    return scenario_loader.generate(payload)


@router.post("/runs", response_model=RunState, status_code=201)
def create_run(payload: RunRequest) -> RunState:
    try:
        return replay_store.create(payload.scenario_id).run
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Scenario not found") from error


@router.post("/signals/generate", response_model=SignalSummary)
def generate_signal(payload: SignalGenerateRequest) -> SignalSummary:
    try:
        record = replay_store.create(payload.scenario_id, payload.sampling_rate_hz, payload.duration_seconds)
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Scenario not found") from error
    return replay_store.summary(record)


@router.post("/runs/{run_id}/replay", response_model=ReplayResponse)
def replay_run(run_id: str, payload: ReplayRequest | None = None) -> ReplayResponse:
    record = replay_store.get(run_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Run not found")
    request = payload or ReplayRequest()
    replay_store.replay(run_id, request.window_seconds, request.step_seconds)
    return ReplayResponse(run_id=run_id, status=record.run.status, windows=record.windows, events=record.events)


@router.get("/runs/{run_id}/features")
def get_features(run_id: str) -> list[dict[str, object]]:
    record = replay_store.get(run_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return [window.model_dump() for window in record.windows]


@router.get("/runs/{run_id}/signal-summary", response_model=SignalSummary)
def get_signal_summary(run_id: str) -> SignalSummary:
    record = replay_store.get(run_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return replay_store.summary(record)


@router.get("/runs/{run_id}/shift-left", response_model=ShiftLeftSummary)
def get_shift_left(run_id: str) -> ShiftLeftSummary:
    record = replay_store.get(run_id)
    if record is None or not record.windows:
        raise HTTPException(status_code=404, detail="Replay not found")
    return shift_left_analyzer.analyze(record)


@router.get("/runs/{run_id}/anomalies", response_model=list[AnomalyEvent])
def get_anomalies(run_id: str) -> list[AnomalyEvent]:
    record = replay_store.get(run_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return record.anomalies


@router.get("/runs/{run_id}/diagnostic-evidence", response_model=list[DiagnosticEvidence])
def get_diagnostic_evidence(run_id: str) -> list[DiagnosticEvidence]:
    record = replay_store.get(run_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return record.evidence


@router.get("/runs/{run_id}/anomaly-summary")
def get_anomaly_summary(run_id: str) -> dict[str, object]:
    record = replay_store.get(run_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return {"run_id": run_id, "current_state": record.anomaly_state, "metrics": record.metrics, "event_count": len(record.anomalies)}


baseline_repository = BaselineRepository()


@router.get("/baseline")
def get_baseline() -> dict[str, object]:
    return baseline_repository.as_dict()


@router.post("/baseline/rebuild")
def rebuild_baseline() -> dict[str, object]:
    baseline_repository.rebuild()
    return baseline_repository.as_dict()


def _orchestration_or_404(run_id: str):
    state = orchestration_store.get(run_id)
    if state is None:
        raise HTTPException(status_code=404, detail="Orchestration run not found")
    return state


@router.post("/runs/{run_id}/investigate")
def investigate_run(run_id: str, max_iterations: int = 3) -> dict[str, object]:
    record = replay_store.get(run_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Run not found")
    if not record.evidence:
        raise HTTPException(status_code=409, detail="Replay must complete before investigation")
    policy = policy_store.current()
    state = orchestration_store.investigate(run_id, record.run.scenario_id, record.evidence, max_iterations, policy.workflows, policy.version)
    record.events.extend(state.get("events", []))
    return state


@router.get("/runs/{run_id}/orchestration-state")
def get_orchestration_state(run_id: str) -> dict[str, object]:
    return _orchestration_or_404(run_id)


@router.get("/runs/{run_id}/hypotheses")
def get_hypotheses(run_id: str) -> list[dict[str, object]]:
    return _orchestration_or_404(run_id).get("hypotheses", [])


@router.get("/runs/{run_id}/evidence")
def get_orchestration_evidence(run_id: str) -> list[dict[str, object]]:
    return [item.model_dump() for item in _orchestration_or_404(run_id).get("evidence_acquired", [])]


@router.get("/runs/{run_id}/sufficiency")
def get_sufficiency(run_id: str) -> dict[str, object]:
    return _orchestration_or_404(run_id).get("evidence_sufficiency", {})


@router.get("/runs/{run_id}/critic-findings")
def get_critic_findings(run_id: str) -> list[dict[str, object]]:
    return _orchestration_or_404(run_id).get("critic_findings", [])


@router.get("/runs/{run_id}/orchestration-summary")
def get_orchestration_summary(run_id: str) -> dict[str, object]:
    state = _orchestration_or_404(run_id)
    return {"run_id": run_id, "closure_status": state.get("closure_status"), "termination_reason": state.get("termination_reason"), "metrics": state.get("metrics", {})}


@router.get("/runs/{run_id}/trace", response_model=list[NodeTraceRecord])
def get_run_trace(run_id: str) -> list[NodeTraceRecord]:
    return [NodeTraceRecord.model_validate(item) for item in _orchestration_or_404(run_id).get("trace", [])]


@router.get("/runs/{run_id}/trace/summary")
def get_trace_summary(run_id: str) -> dict[str, object]:
    trace = _orchestration_or_404(run_id).get("trace", [])
    return {"run_id": run_id, "node_count": len(trace), "completed": sum(item.get("status") == "COMPLETED" for item in trace), "failed": sum(item.get("status") == "FAILED" for item in trace)}


@router.get("/runs/{run_id}/node-results")
def get_node_results(run_id: str) -> list[dict[str, object]]: return _orchestration_or_404(run_id).get("trace", [])


@router.post("/orchestration/investigate")
def investigate_compact_evidence(payload: OrchestrationRequest) -> dict[str, object]:
    policy = policy_store.current()
    return orchestration_store.investigate(payload.run_id, payload.scenario_id, payload.diagnostic_evidence, payload.max_iterations, policy.workflows, policy.version)


@router.get("/runs/{run_id}/diagnosis", response_model=DiagnosisResult)
def get_diagnosis(run_id: str) -> DiagnosisResult:
    return DiagnosisResult.model_validate(_orchestration_or_404(run_id).get("diagnosis", {}))


@router.get("/runs/{run_id}/actions", response_model=list[RecommendedAction])
def get_actions(run_id: str) -> list[RecommendedAction]:
    return [RecommendedAction.model_validate(item) for item in _orchestration_or_404(run_id).get("recommended_actions", [])]


@router.get("/runs/{run_id}/final-critic", response_model=FinalCriticResult)
def get_final_critic(run_id: str) -> FinalCriticResult:
    return FinalCriticResult.model_validate(_orchestration_or_404(run_id).get("final_critic", {}))


@router.get("/runs/{run_id}/final-result", response_model=FinalResult)
def get_final_result(run_id: str) -> FinalResult:
    state = _orchestration_or_404(run_id)
    return FinalResult(run_id=run_id, diagnosis=DiagnosisResult.model_validate(state["diagnosis"]), actions=[RecommendedAction.model_validate(item) for item in state["recommended_actions"]], final_critic=FinalCriticResult.model_validate(state["final_critic"]), release_status=state["release_status"])


@router.post("/runs/{run_id}/evaluate", response_model=EvaluationResult)
def evaluate_run(run_id: str) -> EvaluationResult:
    state = _orchestration_or_404(run_id)
    result = evaluator.evaluate(state)
    orchestration_store.evaluations[run_id] = result
    record = replay_store.get(run_id)
    if record is not None:
        record.events.append({"event_type": "evaluation_completed", "run_id": run_id, "payload": {"overall_score": result.overall_score}})
    return result


@router.get("/runs/{run_id}/evaluation", response_model=EvaluationResult)
def get_evaluation(run_id: str) -> EvaluationResult:
    _orchestration_or_404(run_id)
    result = orchestration_store.evaluations.get(run_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Evaluation not found")
    return result


@router.get("/learning/failures", response_model=list[FailureRecord])
def get_failures() -> list[FailureRecord]:
    return list(learning_service.failures.values())


@router.get("/learning/failures/{failure_id}", response_model=FailureRecord)
def get_failure(failure_id: str) -> FailureRecord:
    failure = learning_service.failures.get(failure_id)
    if failure is None: raise HTTPException(status_code=404, detail="Failure not found")
    return failure


@router.get("/learning/proposals", response_model=list[LearningProposal])
def get_proposals() -> list[LearningProposal]:
    return list(learning_service.proposals.values())


@router.get("/learning/proposals/{proposal_id}", response_model=LearningProposal)
def get_proposal(proposal_id: str) -> LearningProposal:
    proposal = learning_service.proposals.get(proposal_id)
    if proposal is None: raise HTTPException(status_code=404, detail="Proposal not found")
    return proposal


@router.post("/learning/analyze/{run_id}", response_model=FailureRecord)
def analyze_learning(run_id: str) -> FailureRecord:
    try:
        failure = learning_service.analyze(run_id)
        record = replay_store.get(run_id)
        if record is not None: record.events.append({"event_type": "failure_detected", "run_id": run_id, "payload": {"failure_id": failure.failure_id, "failure_type": failure.failure_type}})
        return failure
    except KeyError as error: raise HTTPException(status_code=404, detail="Orchestration run not found") from error


@router.post("/learning/proposals/from-failure/{failure_id}", response_model=LearningProposal)
def create_learning_proposal(failure_id: str) -> LearningProposal:
    try:
        proposal = learning_service.propose(failure_id)
        failure = learning_service.failures.get(failure_id)
        if failure:
            record = replay_store.get(failure.run_id)
            if record is not None: record.events.append({"event_type": "learning_proposal_created", "run_id": failure.run_id, "payload": {"proposal_id": proposal.proposal_id, "learning_layer": proposal.learning_layer}})
        return proposal
    except KeyError as error: raise HTTPException(status_code=404, detail="Failure not found") from error


@router.post("/learning/proposals/{proposal_id}/validate", response_model=LearningProposal)
def validate_learning(proposal_id: str) -> LearningProposal:
    try:
        proposal = learning_service.validate(proposal_id)
        for failure_id in proposal.failure_ids:
            failure = learning_service.failures.get(failure_id)
            record = replay_store.get(failure.run_id) if failure else None
            if record is not None: record.events.append({"event_type": "learning_validation_completed", "run_id": failure.run_id, "payload": {"proposal_id": proposal_id, "status": proposal.approval_status}})
        return proposal
    except KeyError as error: raise HTTPException(status_code=404, detail="Proposal not found") from error


@router.post("/learning/proposals/{proposal_id}/approve", response_model=LearningProposal)
def approve_learning(proposal_id: str) -> LearningProposal:
    try:
        proposal = learning_service.approve(proposal_id)
        for failure_id in proposal.failure_ids:
            failure = learning_service.failures.get(failure_id)
            record = replay_store.get(failure.run_id) if failure else None
            if record is not None: record.events.append({"event_type": "policy_approved", "run_id": failure.run_id, "payload": {"proposal_id": proposal_id}})
        return proposal
    except (KeyError, ValueError) as error: raise HTTPException(status_code=409, detail=str(error)) from error


@router.post("/learning/proposals/{proposal_id}/reject", response_model=LearningProposal)
def reject_learning(proposal_id: str) -> LearningProposal:
    try: return learning_service.reject(proposal_id)
    except KeyError as error: raise HTTPException(status_code=404, detail="Proposal not found") from error


@router.post("/learning/proposals/{proposal_id}/apply", response_model=LearningProposal)
def apply_learning(proposal_id: str) -> LearningProposal:
    try:
        proposal = learning_service.apply(proposal_id)
        for failure_id in proposal.failure_ids:
            failure = learning_service.failures.get(failure_id)
            record = replay_store.get(failure.run_id) if failure else None
            if record is not None: record.events.append({"event_type": "policy_applied", "run_id": failure.run_id, "payload": {"proposal_id": proposal_id, "policy_version": proposal.proposed_policy.get("version", "unknown")}})
        return proposal
    except (KeyError, ValueError) as error: raise HTTPException(status_code=409, detail=str(error)) from error


@router.get("/learning/policy", response_model=PolicyVersion)
def get_learning_policy() -> PolicyVersion: return policy_store.current()


@router.get("/learning/policy/history", response_model=list[PolicyVersion])
def get_learning_policy_history() -> list[PolicyVersion]: return policy_store.history()


@router.post("/learning/policies/{version_id}/rollback", response_model=PolicyVersion)
def rollback_learning_policy(version_id: str) -> PolicyVersion:
    try:
        selected = policy_store.rollback(version_id)
        sqlite_database.audit("POLICY_ROLLED_BACK", {"event_type": "POLICY_ROLLED_BACK", "object_type": "policy_version", "object_id": version_id, "previous_state": "ACTIVE", "new_state": "ACTIVE", "reason": "Explicit rollback request", "actor_type": "USER"}, f"rollback-{version_id}", __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat())
        return selected
    except KeyError as error: raise HTTPException(status_code=404, detail="Policy version not found") from error


@router.get("/learning/clusters")
def get_learning_clusters() -> list[dict[str, object]]: return learning_service.clusters()


@router.get("/learning/calibration")
def get_calibration_curve() -> dict[str, object]: return learning_analytics.calibration_curve(list(orchestration_store.evaluations.values()))


@router.get("/learning/audit", response_model=list[AuditEvent])
def get_learning_audit() -> list[AuditEvent]: return [AuditEvent.model_validate({**item, "event_id": item.get("event_id", f"audit-{index}"), "timestamp": item.get("created_at", ""), "event_type": item.get("event_type", "AUDIT"), "object_type": item.get("object_type", "learning"), "object_id": item.get("object_id", "")}) for index, item in enumerate(sqlite_database.list("audit_events"))]


@router.post("/experiments/scenario-bank", response_model=PolicyExperiment)
def run_scenario_bank(payload: BatchRequest) -> PolicyExperiment:
    current = policy_store.current().version
    experiment = learning_analytics.experiment(payload.scenario_ids, payload.repetitions, current, payload.policy_version or current)
    sqlite_database.audit("EXPERIMENT_COMPLETED", {"event_type": "EXPERIMENT_COMPLETED", "object_type": "experiment", "object_id": experiment.experiment_id, "previous_state": "STARTED", "new_state": experiment.status, "reason": "Scenario-bank batch completed", "actor_type": "SYSTEM"}, f"experiment-{experiment.experiment_id}", __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat())
    return experiment


@router.get("/experiments/{experiment_id}", response_model=PolicyExperiment)
def get_experiment(experiment_id: str) -> PolicyExperiment:
    for item in sqlite_database.list("experiments"):
        if item.get("experiment_id") == experiment_id: return PolicyExperiment.model_validate(item)
    raise HTTPException(status_code=404, detail="Experiment not found")


@router.get("/learning/before-after")
def get_learning_before_after() -> dict[str, object]: return {"results": [item.model_dump() for item in learning_service.before_after.values()], "comparison": [learning_analytics.compare(item.before_metrics, item.after_metrics) for item in learning_service.before_after.values()]}


@router.get("/learning/regressions")
def get_learning_regressions() -> list[dict[str, object]]:
    return [finding.model_dump() for result in learning_service.before_after.values() for finding in learning_analytics.regressions(result.before_metrics, result.after_metrics)]


@router.post("/runs/{run_id}/rerun-with-policy", response_model=BeforeAfterResult)
def rerun_with_policy(run_id: str) -> BeforeAfterResult:
    try:
        result = learning_service.rerun(run_id)
        record = replay_store.get(run_id)
        if record is not None: record.events.extend([{"event_type": "rerun_started", "run_id": run_id, "payload": {"policy_version": result.policy_after}}, {"event_type": "rerun_completed", "run_id": run_id, "payload": {"policy_version": result.policy_after}}, {"event_type": "before_after_available", "run_id": run_id, "payload": {"delta_metrics": result.delta_metrics}}])
        return result
    except KeyError as error: raise HTTPException(status_code=404, detail="Run or replay not found") from error


@router.get("/runs/{run_id}/before-after", response_model=BeforeAfterResult)
def get_before_after(run_id: str) -> BeforeAfterResult:
    result = learning_service.before_after.get(run_id)
    if result is None: raise HTTPException(status_code=404, detail="Before/after result not found")
    return result


@router.get("/learning/metrics", response_model=LearningMetrics)
def get_learning_metrics() -> LearningMetrics:
    failures = list(learning_service.failures.values())
    rewards = learning_service.rewards
    evaluations = list(orchestration_store.evaluations.values())
    return LearningMetrics(failure_count=len(failures), proposal_count=len(learning_service.proposals), applied_policy_version=policy_store.current().version, success_rate=sum(not item.failure_detected for item in evaluations) / len(evaluations) if evaluations else 0.0, diagnosis_accuracy=sum(bool(item.diagnosis_correct) for item in evaluations if item.diagnosis_correct is not None) / sum(item.diagnosis_correct is not None for item in evaluations) if any(item.diagnosis_correct is not None for item in evaluations) else 0.0, correct_abstention_rate=sum(bool(item.correct_abstention) for item in evaluations if item.correct_abstention is not None) / sum(item.correct_abstention is not None for item in evaluations) if any(item.correct_abstention is not None for item in evaluations) else 0.0, evidence_sufficiency=sum(item.evidence_sufficiency_score for item in evaluations) / len(evaluations) if evaluations else 0.0, average_tool_calls=sum(item.tool_calls for item in failures) / len(failures) if failures else 0.0, average_latency=sum(item.evidence_efficiency_score for item in failures) / len(failures) if failures else 0.0, over_retrieval_rate=sum(item.failure_type == "OVER_RETRIEVAL" for item in failures) / len(failures) if failures else 0.0, calibration_error=sum(1 - item.calibration_score for item in evaluations) / len(evaluations) if evaluations else 0.0, workflow_reward=sum(item.total_reward for item in rewards) / len(rewards) if rewards else 0.0)


@router.websocket("/ws/runs/{run_id}")
async def run_events(websocket: WebSocket, run_id: str) -> None:
    record = replay_store.get(run_id)
    if record is None:
        await websocket.close(code=1008, reason="Run not found")
        return
    await websocket.accept()
    try:
        for event in record.events:
            await websocket.send_json(event)
        await websocket.close()
    except WebSocketDisconnect:
        return
