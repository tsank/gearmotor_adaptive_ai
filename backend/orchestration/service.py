from time import perf_counter
from typing import Any

from backend.models.diagnostic import DiagnosticEvidence
from backend.orchestration.graph import orchestration_graph
from backend.orchestration.state import OrchestrationState


class OrchestrationStore:
    def __init__(self) -> None:
        self.states: dict[str, OrchestrationState] = {}
        self.evaluations: dict[str, object] = {}

    def investigate(self, run_id: str, scenario_id: str, evidence: list[DiagnosticEvidence], max_iterations: int = 3, workflow_policy: dict[str, list[str]] | None = None, policy_version: str = "v1") -> OrchestrationState:
        initial: OrchestrationState = {
            "run_id": run_id,
            "scenario_id": scenario_id,
            "diagnostic_evidence": evidence,
            "evidence_acquired": [],
            "evidence_requested": [],
            "evidence_unavailable": [],
            "evidence_conflicts": [],
            "iteration_count": 0,
            "max_iterations": max_iterations,
            "events": [],
            "node_status": {},
            "critic_findings": [],
            "confidence_history": [],
            "workflow_policy": workflow_policy or {},
            "policy_version": policy_version,
            "node_timings": {},
        }
        orchestration_started = perf_counter()
        result = orchestration_graph.invoke(initial, config={"recursion_limit": max(25, max_iterations * 10)})
        orchestration_latency_ms = (perf_counter() - orchestration_started) * 1000.0
        result["metrics"] = {
            "evidence_sources_requested": float(len(result.get("evidence_requested", []))),
            "evidence_sources_acquired": float(len(result.get("evidence_acquired", []))),
            "evidence_sources_unavailable": float(len(result.get("evidence_unavailable", []))),
            "evidence_sources_skipped": float(max(0, 7 - len(result.get("evidence_requested", [])))),
            "orchestration_iterations": float(result.get("iteration_count", 0)),
            "tool_calls": float(len(result.get("evidence_requested", []))),
            "evidence_sufficiency_score": float(result.get("evidence_sufficiency", {}).get("score", 0.0)),
            "top_hypothesis_confidence": max((item.get("current_confidence", 0.0) for item in result.get("hypotheses", [])), default=0.0),
            "confidence_margin": self._confidence_margin(result),
            "critic_findings_count": float(len(result.get("critic_findings", []))),
            "latency_ms": round(orchestration_latency_ms, 3),
        }
        orchestration_trace = [{"run_id": run_id, "node_id": node, "node_name": node.replace("_", " ").title(), "stage": "orchestration", "status": "EXECUTED" if status == "COMPLETED" else status, "input_summary": "compact state", "output_summary": status.lower(), "decision_summary": "deterministic node result", "evidence_in": [], "evidence_out": [], "confidence_before": None, "confidence_after": None} for node, status in result.get("node_status", {}).items()]
        scenario = result.get("diagnostic_evidence", [None])[0]
        pipeline_trace = [
            ("scenario-interpreter", "Scenario Interpreter", "scenario", "EXECUTED", "canonical scenario input", "observable conditions parsed"),
            ("lf-signal-generator", "LF Signal Generator", "signal", "EXECUTED", "scenario seed", "60 observations at 1 Hz"),
            ("hf-burst-generator", "HF Burst Generator", "signal", "UNAVAILABLE" if scenario and scenario.signal_quality.status != "GOOD" else "EXECUTED", "aligned time context", "2 second diagnostic burst"),
            ("edge-signal-processor", "Edge Signal Processor", "features", "EXECUTED", "HF burst", "compact FFT/STFT features"),
            ("anomaly-detection", "Anomaly Detection", "anomaly", "EXECUTED", "SignalFeatures", scenario.anomaly_family if scenario else "unknown"),
            ("evaluation", "Evaluation", "evaluation", "EXECUTED", "final output", "independent evaluator"),
            ("learning-analysis", "Learning Analysis", "learning", "EXECUTED", "evaluation result", "failure classification"),
        ]
        family = scenario.anomaly_family if scenario else "UNKNOWN_ANOMALY"
        tool_trace = [{"run_id": run_id, "node_id": f"evidence-{item.evidence_type}", "node_name": item.evidence_type.replace("_", " ").title(), "stage": "evidence", "status": "EXECUTED" if item.status == "available" else "UNAVAILABLE", "input_summary": "planner selection", "output_summary": item.summary or item.status, "decision_summary": item.status, "evidence_in": [], "evidence_out": [item.evidence_type]} for item in result.get("evidence_acquired", [])]
        skipped = ["oil_analysis", "historical_incidents", "OEM_limits"]
        tool_trace += [{"run_id": run_id, "node_id": f"skipped-{item}", "node_name": item.replace("_", " ").title(), "stage": "evidence", "status": "SKIPPED", "input_summary": "not selected by planner", "output_summary": "not retrieved", "decision_summary": "selective retrieval", "evidence_in": [], "evidence_out": []} for item in skipped if item not in {trace["node_id"].replace("evidence-", "") for trace in tool_trace}]
        timings = result.get("node_timings", {})
        result["trace"] = [{"run_id": run_id, "node_id": node_id, "node_name": name, "stage": stage, "status": status, "input_summary": input_summary, "output_summary": output_summary, "decision_summary": output_summary, "evidence_in": [], "evidence_out": [], "confidence_before": None, "confidence_after": None, "duration_ms": None} for node_id, name, stage, status, input_summary, output_summary in pipeline_trace] + [{**item, "duration_ms": round(timings.get("evidence_retrieval", 0.0) / max(1, len(tool_trace)), 3)} for item in tool_trace] + [{**item, "duration_ms": round(timings.get(node_id, 0.0), 3)} for item in orchestration_trace for node_id in [item["node_id"]]]
        self.states[run_id] = result
        return result

    def get(self, run_id: str) -> OrchestrationState | None:
        return self.states.get(run_id)

    @staticmethod
    def _confidence_margin(state: OrchestrationState) -> float:
        confidences = sorted((item.get("current_confidence", 0.0) for item in state.get("hypotheses", [])), reverse=True)
        return confidences[0] - confidences[1] if len(confidences) > 1 else confidences[0] if confidences else 0.0


orchestration_store = OrchestrationStore()
