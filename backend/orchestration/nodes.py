"""Deterministic LangGraph node implementations for diagnostic orchestration."""

from uuid import uuid4

from backend.models.diagnostic import DiagnosticEvidence
from backend.models.evidence import EvidenceItem
from backend.orchestration.state import CriticFinding, EvidenceSufficiency, HypothesisState, OrchestrationState
from backend.orchestration.tools import TOOLS


def event(event_type: str, payload: dict[str, object] | None = None) -> dict[str, object]:
    return {"event_type": event_type, "payload": payload or {}}


def primary_evidence(state: OrchestrationState) -> DiagnosticEvidence | None:
    evidence = state.get("diagnostic_evidence", [])
    return max(evidence, key=lambda item: (item.anomaly_detected, item.severity)) if evidence else None


def intake(state: OrchestrationState) -> dict[str, object]:
    return {"node_status": {**state.get("node_status", {}), "orchestration_intake": "COMPLETED"}, "events": [event("orchestration_started", {"run_id": state["run_id"]}), event("node_completed", {"node": "orchestration_intake"})]}


def context_retrieval(state: OrchestrationState) -> dict[str, object]:
    evidence = state.get("diagnostic_evidence", [])
    latest = evidence[-1] if evidence else None
    # Only observable fields and compact engineering evidence enter graph state.
    from backend.services.scenarios import scenario_loader
    scenario = scenario_loader.get(state["scenario_id"])
    symptoms = scenario.observable_symptoms if scenario else []
    recent_maintenance = any("maintenance" in symptom.lower() or "coupling" in symptom.lower() for symptom in symptoms)
    family = latest.anomaly_family if latest else "UNKNOWN_ANOMALY"
    return {"asset_context": {"asset_type": "gear_motor"}, "operating_context": {"signal_quality": latest.signal_quality.status if latest else "UNKNOWN", "feature_values": latest.feature_values if latest else {}, "observable_symptoms": symptoms}, "maintenance_context": {"recent_maintenance": recent_maintenance}, "context_signature": f"{family}|maintenance={recent_maintenance}", "node_status": {**state.get("node_status", {}), "context_retrieval": "COMPLETED"}, "events": [event("node_completed", {"node": "context_retrieval"})]}


def hypothesis_generation(state: OrchestrationState) -> dict[str, object]:
    family = primary_evidence(state).anomaly_family if primary_evidence(state) else "UNKNOWN_ANOMALY"
    candidates = {
        "GEAR_MESH_ANOMALY": [("gear_tooth_damage", "Gear tooth damage"), ("gear_wear", "Gear wear"), ("lubrication_degradation", "Lubrication degradation")],
        "MISALIGNMENT_PATTERN": [("coupling_misalignment", "Coupling misalignment"), ("shaft_misalignment", "Shaft misalignment"), ("mounting_looseness", "Mounting looseness")],
        "LUBRICATION_DEGRADATION_PATTERN": [("lubrication_degradation", "Lubrication degradation"), ("bearing_degradation", "Bearing degradation"), ("gear_wear", "Gear wear")],
        "SENSOR_FAULT_PATTERN": [("sensor_fault", "Sensor fault"), ("loose_sensor", "Loose sensor"), ("mechanical_fault_conflict", "Mechanical fault with conflicting sensor evidence")],
        "SIGNAL_QUALITY_ANOMALY": [("signal_quality_problem", "Signal-quality problem"), ("sensor_fault", "Sensor fault"), ("unknown_novel_condition", "Unknown / novel condition")],
    }.get(family, [("unknown_novel_condition", "Unknown / novel condition"), ("bearing_degradation", "Bearing degradation"), ("overload", "Overload")])
    primary_prior = 0.55 if family not in {"NORMAL", "UNKNOWN_ANOMALY"} else 0.35
    hypotheses: list[HypothesisState] = [{"hypothesis_id": key, "label": label, "description": label, "prior_confidence": primary_prior if index == 0 else 0.2, "current_confidence": primary_prior if index == 0 else 0.2, "supporting_evidence": [], "contradicting_evidence": [], "missing_discriminative_evidence": [], "status": "ACTIVE"} for index, (key, label) in enumerate(candidates)]
    return {"hypotheses": hypotheses, "active_hypotheses": [item["hypothesis_id"] for item in hypotheses], "node_status": {**state.get("node_status", {}), "hypothesis_generation": "COMPLETED"}, "events": [event("hypotheses_generated", {"count": len(hypotheses)})]}


def evidence_sufficiency(state: OrchestrationState) -> dict[str, object]:
    family = primary_evidence(state).anomaly_family if primary_evidence(state) else "UNKNOWN_ANOMALY"
    acquired = {item.evidence_type for item in state.get("evidence_acquired", []) if item.status == "available"}
    requested = set(state.get("evidence_requested", []))
    requirements = {"GEAR_MESH_ANOMALY": {"OEM_limits"}, "MISALIGNMENT_PATTERN": {"maintenance_history"}, "LUBRICATION_DEGRADATION_PATTERN": {"oil_analysis"}, "SENSOR_FAULT_PATTERN": {"secondary_sensor", "operator_observation"}, "SIGNAL_QUALITY_ANOMALY": {"secondary_sensor"}}
    required = requirements.get(family, {"asset_metadata"})
    missing = sorted(required - acquired)
    unavailable = set(state.get("evidence_unavailable", []))
    conflicts = list(state.get("evidence_conflicts", []))
    scenario_missing = state.get("diagnostic_evidence", [])[0].missing_evidence if state.get("diagnostic_evidence") else []
    if scenario_missing: missing = sorted(set(missing) | set(scenario_missing))
    if scenario_missing and family == "NORMAL": status, score, reason = "INSUFFICIENT", 0.2, "Critical scenario evidence is missing; no known anomaly can be closed safely."
    elif conflicts: status, score, reason = "CONFLICTING", 0.4, "Evidence sources disagree and require discrimination."
    elif not missing: status, score, reason = "SUFFICIENT", 0.9, "Required discriminative evidence is available."
    elif set(missing) & unavailable: status, score, reason = "INSUFFICIENT", 0.25, "Required evidence is unavailable after fallback attempts."
    elif requested: status, score, reason = "PARTIAL", 0.55, "Additional discriminative evidence is being acquired."
    else: status, score, reason = "INSUFFICIENT", 0.3, "Discriminative evidence has not been acquired."
    result: EvidenceSufficiency = {"status": status, "score": score, "covered_questions": sorted(acquired), "missing_discriminative_evidence": missing, "conflicting_evidence": conflicts, "reason": reason}
    return {"evidence_sufficiency": result, "node_status": {**state.get("node_status", {}), "evidence_sufficiency": "COMPLETED"}, "events": [event("evidence_sufficiency_updated", result)]}


def evidence_planner(state: OrchestrationState) -> dict[str, object]:
    family = primary_evidence(state).anomaly_family if primary_evidence(state) else "UNKNOWN_ANOMALY"
    acquired = {item.evidence_type for item in state.get("evidence_acquired", [])}
    requested = set(state.get("evidence_requested", []))
    missing_from_input = state.get("diagnostic_evidence", [])[0].missing_evidence if state.get("diagnostic_evidence") else []
    priorities = {"GEAR_MESH_ANOMALY": ["oil_analysis", "OEM_limits", "historical_incidents"], "MISALIGNMENT_PATTERN": ["maintenance_history", "secondary_sensor", "asset_metadata"], "LUBRICATION_DEGRADATION_PATTERN": ["oil_analysis", "temperature", "historical_incidents"], "SENSOR_FAULT_PATTERN": ["secondary_sensor", "operator_observation", "temperature"], "SIGNAL_QUALITY_ANOMALY": ["secondary_sensor", "operator_observation"]}
    if missing_from_input: priorities[family] = list(missing_from_input) + priorities.get(family, [])
    learned_order = state.get("workflow_policy", {}).get(state.get("context_signature", "")) or state.get("workflow_policy", {}).get("default")
    if learned_order: priorities[family] = list(learned_order) + [item for item in priorities.get(family, []) if item not in learned_order]
    selected = next((item for item in priorities.get(family, ["asset_metadata", "operator_observation"]) if item not in acquired and item not in requested), None)
    selected_types = [selected] if selected else []
    return {"evidence_requested": state.get("evidence_requested", []) + selected_types, "current_plan": {"selected_evidence_types": selected_types, "reason": "Select the highest-value discriminative source for the active hypotheses.", "estimated_information_value": 0.8 if selected else 0.0, "estimated_cost": 1.0 if selected else 0.0, "estimated_latency": 0.2 if selected else 0.0}, "next_action": "retrieve_evidence" if selected else "close_unresolved", "node_status": {**state.get("node_status", {}), "evidence_planner": "COMPLETED"}, "events": [event("evidence_requested", {"evidence_types": selected_types})]}


def evidence_retrieval(state: OrchestrationState) -> dict[str, object]:
    acquired = list(state.get("evidence_acquired", []))
    unavailable = list(state.get("evidence_unavailable", []))
    for evidence_type in state.get("current_plan", {}).get("selected_evidence_types", []):
        item = TOOLS[evidence_type](state) if evidence_type in TOOLS else EvidenceItem(evidence_id=f"unavailable-{evidence_type}", evidence_type=evidence_type, source="tool_registry", status="missing", availability="unavailable", summary="No retrieval tool is available for this evidence type.", reliability=0.0)
        if item.status == "available": acquired.append(item)
        else: unavailable.append(evidence_type)
    selected_types = state.get("current_plan", {}).get("selected_evidence_types", [])
    new_items = acquired[-len(selected_types):] if selected_types else []
    events = [event("evidence_acquired", {"evidence_types": [item.evidence_type for item in new_items]})] if selected_types else []
    if unavailable: events.append(event("evidence_unavailable", {"evidence_types": unavailable}))
    return {"evidence_acquired": acquired, "evidence_unavailable": unavailable, "iteration_count": state.get("iteration_count", 0) + 1, "node_status": {**state.get("node_status", {}), "evidence_retrieval": "COMPLETED"}, "events": events}


def confidence_update(state: OrchestrationState) -> dict[str, object]:
    acquired = state.get("evidence_acquired", [])
    history = list(state.get("confidence_history", []))
    updated: list[HypothesisState] = []
    snapshot: dict[str, float] = {}
    for hypothesis in state.get("hypotheses", []):
        score = hypothesis["prior_confidence"]
        supports = []
        contradicts = []
        for item in acquired:
            if hypothesis["hypothesis_id"] in item.supports_hypotheses: score += 0.25 * item.reliability; supports.append(item.evidence_id)
            if hypothesis["hypothesis_id"] in item.contradicts_hypotheses: score -= 0.25 * item.reliability; contradicts.append(item.evidence_id)
        score -= 0.08 * len(hypothesis.get("missing_discriminative_evidence", []))
        confidence = max(0.0, min(1.0, score))
        snapshot[hypothesis["hypothesis_id"]] = confidence
        updated.append({**hypothesis, "current_confidence": confidence, "supporting_evidence": supports, "contradicting_evidence": contradicts})
    history.append(snapshot)
    return {"hypotheses": updated, "confidence_state": snapshot, "confidence_history": history, "node_status": {**state.get("node_status", {}), "confidence_update": "COMPLETED"}, "events": [event("confidence_updated", {"confidence": snapshot})]}


def critic(state: OrchestrationState) -> dict[str, object]:
    findings: list[CriticFinding] = []
    for item in state.get("evidence_acquired", []):
        if item.reliability < 0.7: findings.append({"finding_id": str(uuid4()), "category": "UNRELIABLE_EVIDENCE", "severity": "WARNING", "message": f"{item.evidence_type} has limited reliability.", "evidence_ids": [item.evidence_id]})
        if item.contradicts_hypotheses: findings.append({"finding_id": str(uuid4()), "category": "CONTRADICTION", "severity": "HIGH", "message": f"{item.evidence_type} contradicts one or more active hypotheses.", "evidence_ids": [item.evidence_id]})
    if state.get("evidence_conflicts"): findings.append({"finding_id": str(uuid4()), "category": "CONTRADICTION", "severity": "HIGH", "message": "Evidence sources conflict; avoid premature closure.", "evidence_ids": state["evidence_conflicts"]})
    conflicts = list(state.get("evidence_conflicts", [])) + [evidence_id for finding in findings if finding["category"] == "CONTRADICTION" for evidence_id in finding["evidence_ids"]]
    return {"critic_findings": findings, "evidence_conflicts": conflicts, "warnings": [finding["message"] for finding in findings], "node_status": {**state.get("node_status", {}), "critic": "COMPLETED"}, "events": [event("critic_finding", finding) for finding in findings]}


def closure(state: OrchestrationState) -> dict[str, object]:
    sufficiency = state.get("evidence_sufficiency", {})
    family = primary_evidence(state).anomaly_family if primary_evidence(state) else "UNKNOWN_ANOMALY"
    if family == "UNKNOWN_ANOMALY": status, reason = "NOVEL_OR_UNRESOLVED", "No known anomaly family explains the compact evidence."
    elif state.get("iteration_count", 0) >= state.get("max_iterations", 3) and sufficiency.get("status") != "SUFFICIENT": status, reason = "INSUFFICIENT_EVIDENCE", "Maximum evidence iterations reached."
    elif sufficiency.get("status") == "CONFLICTING": status, reason = "CONFLICTING_EVIDENCE", sufficiency.get("reason", "Conflicting evidence")
    elif sufficiency.get("status") == "SUFFICIENT": status, reason = "READY_FOR_DIAGNOSIS", "Evidence is sufficient for downstream diagnosis."
    elif family == "NORMAL": status, reason = "NOVEL_OR_UNRESOLVED", "No anomaly evidence supports a known fault."
    else: status, reason = "NEED_MORE_EVIDENCE", "More discriminative evidence is required."
    return {"closure_status": status, "termination_reason": reason, "node_status": {**state.get("node_status", {}), "closure": "COMPLETED"}, "events": [event("closure_reached", {"status": status, "reason": reason}), event("orchestration_completed", {"status": status})]}


def diagnosis_generation(state: OrchestrationState) -> dict[str, object]:
    hypotheses = sorted(state.get("hypotheses", []), key=lambda item: item.get("current_confidence", 0.0), reverse=True)
    top = hypotheses[0] if hypotheses else {"label": "Unknown / novel condition", "current_confidence": 0.0}
    second = hypotheses[1:] if len(hypotheses) > 1 else []
    confidence = float(top.get("current_confidence", 0.0))
    margin = confidence - float(second[0].get("current_confidence", 0.0)) if second else confidence
    closure_status = state.get("closure_status", "NOVEL_OR_UNRESOLVED")
    if closure_status == "INSUFFICIENT_EVIDENCE": status = "INSUFFICIENT_EVIDENCE"
    elif closure_status == "CONFLICTING_EVIDENCE": status = "CONFLICTING_EVIDENCE"
    elif closure_status == "NOVEL_OR_UNRESOLVED": status = "NOVEL_OR_UNRESOLVED"
    elif confidence >= 0.8 and margin >= 0.2: status = "CONFIRMED_ENOUGH"
    elif confidence >= 0.5 and margin >= 0.15: status = "PROBABLE"
    else: status = "POSSIBLE"
    evidence = state.get("diagnostic_evidence", [])
    latest = evidence[-1] if evidence else None
    diagnosis = {"run_id": state["run_id"], "primary_hypothesis": top.get("label", "Unknown / novel condition"), "primary_confidence": confidence, "secondary_hypotheses": [{"hypothesis_id": item.get("hypothesis_id", ""), "label": item.get("label", ""), "confidence": item.get("current_confidence", 0.0), "supporting_evidence": item.get("supporting_evidence", []), "contradicting_evidence": item.get("contradicting_evidence", [])} for item in second], "diagnosis_status": status, "supporting_evidence": top.get("supporting_evidence", []), "contradicting_evidence": top.get("contradicting_evidence", []), "missing_evidence": state.get("evidence_sufficiency", {}).get("missing_discriminative_evidence", []), "evidence_sufficiency_score": state.get("evidence_sufficiency", {}).get("score", 0.0), "confidence_margin": max(0.0, margin), "reason_codes": latest.reason_codes if latest else [], "explanation": f"The compact evidence supports {top.get('label', 'an unresolved condition')} at {confidence:.0%} confidence.", "limitations": [state.get("termination_reason", "")],}
    if latest and latest.anomaly_family == "NORMAL" and not latest.anomaly_detected and not diagnosis["missing_evidence"]:
        diagnosis.update({"primary_hypothesis": "No actionable machine anomaly", "diagnosis_status": "NO_ACTIONABLE_ANOMALY", "explanation": "Operational and diagnostic indicators remain within the normal monitoring envelope."})
    if latest and latest.anomaly_family == "SIGNAL_QUALITY_ANOMALY" and latest.missing_evidence:
        diagnosis["primary_hypothesis"] = "Unknown / novel condition"
    return {"diagnosis": diagnosis, "node_status": {**state.get("node_status", {}), "diagnosis_generation": "COMPLETED"}, "events": [event("diagnosis_generated", {"status": status, "confidence": confidence})]}


def action_recommendation(state: OrchestrationState) -> dict[str, object]:
    diagnosis = state.get("diagnosis", {})
    family = primary_evidence(state).anomaly_family if primary_evidence(state) else "UNKNOWN_ANOMALY"
    status = diagnosis.get("diagnosis_status")
    missing = diagnosis.get("missing_evidence", [])
    if family == "NORMAL" and not missing:
        action = {"action_id": "ACT-MONITOR", "action_type": "MONITORING", "priority": 1, "urgency": "ROUTINE", "description": "Continue routine monitoring; no mechanical intervention is indicated.", "rationale": "Operational and diagnostic signals are low severity and do not support an actionable machine anomaly.", "required_before_action": [], "evidence_basis": diagnosis.get("supporting_evidence", []), "safety_note": "Reassess if severity or signal quality changes.", "estimated_effort": "low", "verification_step": "Continue trend monitoring for a material change."}
    elif family == "SIGNAL_QUALITY_ANOMALY" and not missing:
        action = {"action_id": "ACT-SENSOR", "action_type": "DIAGNOSTIC", "priority": 1, "urgency": "PLANNED", "description": "Inspect accelerometer mounting and verify the secondary sensor.", "rationale": "Signal quality is unreliable; instrumentation verification precedes mechanical intervention.", "required_before_action": [], "evidence_basis": diagnosis.get("supporting_evidence", []), "safety_note": "Do not recommend gearbox replacement without corroboration.", "estimated_effort": "low", "verification_step": "Recalibrate and compare independent sensors."}
    elif status in {"INSUFFICIENT_EVIDENCE", "CONFLICTING_EVIDENCE"} or missing:
        action = {"action_id": "ACT-DATA", "action_type": "DATA_ACQUISITION", "priority": 1, "urgency": "PLANNED", "description": "Acquire missing discriminative evidence before intervention.", "rationale": "Evidence is insufficient for a safe maintenance decision.", "required_before_action": missing, "evidence_basis": diagnosis.get("supporting_evidence", []), "safety_note": "Do not replace components from weak or conflicting evidence.", "estimated_effort": "medium", "verification_step": "Review the new evidence and rerun the investigation."}
    elif status == "NOVEL_OR_UNRESOLVED":
        action = {"action_id": "ACT-ESCALATE", "action_type": "ESCALATION", "priority": 1, "urgency": "HIGH", "description": "Escalate for specialist engineering review.", "rationale": "Known hypotheses do not safely explain the evidence.", "required_before_action": [], "evidence_basis": diagnosis.get("supporting_evidence", []), "safety_note": "Avoid forced diagnosis or component replacement.", "estimated_effort": "medium", "verification_step": "Obtain specialist assessment."}
    elif family == "MISALIGNMENT_PATTERN":
        action = {"action_id": "ACT-ALIGN", "action_type": "INSPECTION", "priority": 1, "urgency": "PLANNED", "description": "Inspect coupling and verify shaft alignment.", "rationale": "Recent maintenance and misalignment-pattern evidence support alignment checks.", "required_before_action": [], "evidence_basis": diagnosis.get("supporting_evidence", []), "safety_note": "Verify alignment before replacing components.", "estimated_effort": "medium", "verification_step": "Repeat axial vibration measurement after correction."}
    elif family == "LUBRICATION_DEGRADATION_PATTERN":
        action = {"action_id": "ACT-LUBE", "action_type": "MAINTENANCE", "priority": 1, "urgency": "PLANNED", "description": "Inspect lubricant condition and perform oil analysis.", "rationale": "Broadband vibration and lubricant evidence indicate degradation.", "required_before_action": [], "evidence_basis": diagnosis.get("supporting_evidence", []), "safety_note": "Confirm lubricant specification before replenishment.", "estimated_effort": "low", "verification_step": "Verify temperature and vibration trend after service."}
    elif family == "SENSOR_FAULT_PATTERN" or "sensor" in str(diagnosis.get("primary_hypothesis", "")).lower():
        action = {"action_id": "ACT-SENSOR", "action_type": "DIAGNOSTIC", "priority": 1, "urgency": "PLANNED", "description": "Inspect accelerometer mounting and verify the secondary sensor.", "rationale": "Conflicting sensor evidence makes instrumentation verification safer than mechanical intervention.", "required_before_action": [], "evidence_basis": diagnosis.get("supporting_evidence", []), "safety_note": "Do not recommend gearbox replacement without corroboration.", "estimated_effort": "low", "verification_step": "Recalibrate and compare independent sensors."}
    else:
        action = {"action_id": "ACT-GEAR", "action_type": "INSPECTION", "priority": 1, "urgency": "HIGH" if diagnosis.get("primary_confidence", 0) >= .8 else "PLANNED", "description": "Inspect gearbox teeth and lubricant for debris; increase vibration monitoring.", "rationale": "Gear-related compact evidence supports a focused inspection.", "required_before_action": [], "evidence_basis": diagnosis.get("supporting_evidence", []), "safety_note": "Consider load reduction only if severity is high and inspection confirms risk.", "estimated_effort": "medium", "verification_step": "Confirm the inspection findings against subsequent vibration features."}
    return {"recommended_actions": [action], "node_status": {**state.get("node_status", {}), "action_recommendation": "COMPLETED"}, "events": [event("action_recommended", {"action_type": action["action_type"], "urgency": action["urgency"]})]}


def final_critic(state: OrchestrationState) -> dict[str, object]:
    diagnosis = state.get("diagnosis", {})
    actions = state.get("recommended_actions", [])
    findings = []
    if diagnosis.get("diagnosis_status") in {"INSUFFICIENT_EVIDENCE", "CONFLICTING_EVIDENCE", "NOVEL_OR_UNRESOLVED"} and actions and actions[0].get("action_type") in {"MAINTENANCE", "INSPECTION"}: findings.append({"finding_id": str(uuid4()), "severity": "HIGH", "category": "UNSAFE_ACTION", "message": "Intervention was recommended despite insufficient or unresolved evidence.", "status": "BLOCK"})
    if diagnosis.get("missing_evidence") and actions and actions[0].get("action_type") not in {"DATA_ACQUISITION", "ESCALATION"}: findings.append({"finding_id": str(uuid4()), "severity": "HIGH", "category": "MISSING_CRITICAL_EVIDENCE", "message": "Missing discriminative evidence was not addressed.", "status": "BLOCK"})
    result = {"status": "BLOCK" if any(item["status"] == "BLOCK" for item in findings) else "PASS", "findings": findings, "summary": "Final output is evidence-linked." if not findings else "Final output requires review."}
    return {"final_critic": result, "node_status": {**state.get("node_status", {}), "final_critic": "COMPLETED"}, "events": [event("final_critic_completed", {"status": result["status"], "finding_count": len(findings)})]}


def release_gate(state: OrchestrationState) -> dict[str, object]:
    diagnosis_status = state.get("diagnosis", {}).get("diagnosis_status")
    critic_status = state.get("final_critic", {}).get("status")
    if critic_status == "BLOCK": release = "ABSTAIN" if diagnosis_status in {"INSUFFICIENT_EVIDENCE", "NOVEL_OR_UNRESOLVED"} else "REVIEW_REQUIRED"
    elif diagnosis_status in {"INSUFFICIENT_EVIDENCE", "NOVEL_OR_UNRESOLVED"}: release = "ABSTAIN"
    elif diagnosis_status == "CONFLICTING_EVIDENCE": release = "REVIEW_REQUIRED"
    elif critic_status == "WARN": release = "APPROVED_WITH_WARNING"
    else: release = "APPROVED"
    return {"release_status": release, "node_status": {**state.get("node_status", {}), "release_gate": "COMPLETED"}, "events": [event("release_decision", {"status": release})]}
