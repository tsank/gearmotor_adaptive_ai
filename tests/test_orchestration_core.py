from backend.main import app
from backend.orchestration.graph import build_graph, route_after_sufficiency
from backend.orchestration.state import OrchestrationState
from backend.models.diagnostic import DiagnosticEvidence
from backend.models.anomaly import SignalQuality


def evidence(family: str = "MISALIGNMENT_PATTERN") -> DiagnosticEvidence:
    return DiagnosticEvidence(run_id="run", window_id=0, anomaly_detected=True, anomaly_family=family, severity=.8, signal_quality=SignalQuality(), confidence=.8)


def test_graph_constructs_with_explicit_routes() -> None:
    graph = build_graph()
    assert graph is not None
    assert route_after_sufficiency({"evidence_sufficiency": {"status": "SUFFICIENT"}, "iteration_count": 0, "max_iterations": 3}) == "confidence_update"
    assert route_after_sufficiency({"evidence_sufficiency": {"status": "PARTIAL"}, "iteration_count": 0, "max_iterations": 3}) == "evidence_planner"


def test_graph_runs_without_llm_and_does_not_receive_ground_truth() -> None:
    state: OrchestrationState = {"run_id": "run", "scenario_id": "SCN-002", "diagnostic_evidence": [evidence()], "iteration_count": 0, "max_iterations": 3, "evidence_acquired": [], "evidence_requested": [], "evidence_unavailable": [], "evidence_conflicts": [], "events": [], "node_status": {}}
    result = build_graph().invoke(state)
    assert result["closure_status"] in {"READY_FOR_DIAGNOSIS", "INSUFFICIENT_EVIDENCE", "NEED_MORE_EVIDENCE"}
    assert all("ground_truth" not in key and "root_cause" not in key for key in result)
    assert result["hypotheses"]
    assert result["confidence_history"]
