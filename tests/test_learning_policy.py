from backend.models.anomaly import SignalQuality
from backend.models.diagnostic import DiagnosticEvidence
from backend.orchestration.nodes import evidence_planner
from backend.learning.policy_store import PolicyStore


def test_context_policy_changes_evidence_selection_order() -> None:
    state = {"diagnostic_evidence": [DiagnosticEvidence(run_id="r", window_id=0, anomaly_detected=True, anomaly_family="MISALIGNMENT_PATTERN", severity=.7, signal_quality=SignalQuality(), confidence=.7)], "evidence_acquired": [], "evidence_requested": [], "context_signature": "MISALIGNMENT_PATTERN|maintenance=True", "workflow_policy": {"MISALIGNMENT_PATTERN|maintenance=True": ["secondary_sensor", "maintenance_history"]}}
    result = evidence_planner(state)
    assert result["current_plan"]["selected_evidence_types"] == ["secondary_sensor"]


def test_policy_store_versions_history_without_overwriting(tmp_path) -> None:
    (tmp_path / "workflow_policy.json").write_text('{"version":"v1","workflows":{},"calibration":{}}')
    (tmp_path / "policy_history.json").write_text('[{"version":"v1","workflows":{},"calibration":{},"change_reason":"initial"}]')
    store = PolicyStore(tmp_path)
    updated = store.apply({"proposed_policy": {"workflows": {"context": ["maintenance_history"]}}}, "test")
    assert updated.version == "v2"
    assert len(store.history()) == 2
    assert store.current().workflows["context"] == ["maintenance_history"]
