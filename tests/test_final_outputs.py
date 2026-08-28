from backend.models.anomaly import SignalQuality
from backend.models.diagnostic import DiagnosticEvidence
from backend.orchestration.graph import build_graph


def evidence(family: str, missing: list[str] | None = None, confidence: float = .8) -> DiagnosticEvidence:
    return DiagnosticEvidence(run_id="final-test", window_id=0, anomaly_detected=family != "NORMAL", anomaly_family=family, severity=.8, signal_quality=SignalQuality(), confidence=confidence, missing_evidence=missing or [], reason_codes=["TEST_SIGNAL"])


def execute(item: DiagnosticEvidence) -> dict:
    return build_graph().invoke({"run_id": item.run_id, "scenario_id": "SCN-002", "diagnostic_evidence": [item], "evidence_acquired": [], "evidence_requested": [], "evidence_unavailable": [], "evidence_conflicts": [], "iteration_count": 0, "max_iterations": 3, "events": [], "node_status": {}, "critic_findings": [], "confidence_history": []})


def test_misalignment_produces_conservative_final_output() -> None:
    result = execute(evidence("MISALIGNMENT_PATTERN"))
    assert result["diagnosis"]["diagnosis_status"] in {"PROBABLE", "POSSIBLE", "INSUFFICIENT_EVIDENCE"}
    assert result["recommended_actions"][0]["action_type"] in {"INSPECTION", "DATA_ACQUISITION"}
    assert result["node_status"]["release_gate"] == "COMPLETED"


def test_insufficient_evidence_abstains_and_acquires_data() -> None:
    result = execute(evidence("NORMAL", ["oil_analysis"]))
    assert result["diagnosis"]["diagnosis_status"] == "INSUFFICIENT_EVIDENCE"
    assert result["recommended_actions"][0]["action_type"] in {"DATA_ACQUISITION", "ESCALATION"}
    assert result["release_status"] == "ABSTAIN"


def test_sensor_quality_cannot_recommend_gearbox_replacement() -> None:
    result = execute(evidence("SIGNAL_QUALITY_ANOMALY"))
    assert result["recommended_actions"][0]["action_type"] in {"DATA_ACQUISITION", "DIAGNOSTIC"}
    assert "replacement" not in result["recommended_actions"][0]["description"].lower()
