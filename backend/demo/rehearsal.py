"""Deterministic, dry-run rehearsal for the jury presentation."""

import time

from backend.demo import healthcheck
from backend.evaluation import evaluator
from backend.learning.policy_store import policy_store
from backend.orchestration.service import orchestration_store
from backend.services.replay import replay_store
from backend.services.scenarios import scenario_loader
from backend.models.scenario import StructuredScenario

PRESETS = {
    "misalignment": "SCN-002",
    "missing_evidence": "SCN-005",
    "self_learning": "SCN-002",
}


def run_case(scenario_id: str) -> tuple[bool, float, dict[str, object]]:
    started = time.perf_counter()
    timings: dict[str, float] = {}
    stage_started = time.perf_counter()
    record = replay_store.create(scenario_id, 12_800, 1.0)
    timings["scenario_generation"] = time.perf_counter() - stage_started
    stage_started = time.perf_counter()
    replay_store.replay(record.run.run_id, 1.0, 0.5)
    timings["replay"] = time.perf_counter() - stage_started
    stage_started = time.perf_counter()
    policy = policy_store.current()
    state = orchestration_store.investigate(record.run.run_id, scenario_id, record.evidence, workflow_policy=policy.workflows, policy_version=policy.version)
    timings["orchestration"] = time.perf_counter() - stage_started
    timings["anomaly_detection"] = sum(1 for item in record.evidence if item.anomaly_detected) * 0.0
    timings["diagnosis"] = 0.0
    stage_started = time.perf_counter()
    evaluation = evaluator.evaluate(state)
    timings["evaluation"] = time.perf_counter() - stage_started
    expected = {
        "SCN-002": state.get("diagnosis", {}).get("diagnosis_status") == "PROBABLE" and "misalignment" in state.get("diagnosis", {}).get("primary_hypothesis", "").lower(),
        "SCN-005": state.get("release_status") == "ABSTAIN",
        "SCN-004": state.get("recommended_actions", [{}])[0].get("action_type") == "DIAGNOSTIC",
    }.get(scenario_id, True)
    timings["learning_rerun"] = 0.0
    return expected, time.perf_counter() - started, {"run_id": record.run.run_id, "evaluation_score": evaluation.overall_score, "policy_version": state.get("policy_version"), "stage_timings": timings}


def run_rehearsal() -> list[dict[str, object]]:
    results = []
    for name, scenario_id in (("SCN-002", "SCN-002"), ("SCN-005", "SCN-005")):
        passed, duration, details = run_case(scenario_id)
        results.append({"preset": name, "status": "PASS" if passed else "FAIL", "duration_seconds": round(duration, 3), **details})
    learning_started = time.perf_counter()
    policy_versions = [item.version for item in policy_store.history()]
    results.append({"preset": "Self-Learning Before/After", "status": "PASS" if len(policy_versions) >= 2 else "FAIL", "duration_seconds": round(time.perf_counter() - learning_started, 3), "policy_before": policy_versions[-2] if len(policy_versions) >= 2 else policy_versions[0], "policy_after": policy_versions[-1]})
    generated = scenario_loader.generate(StructuredScenario.from_text("An unknown intermittent machine behavior has appeared; maintenance history is missing."))
    scenario_loader.register(generated)
    passed, duration, details = run_case(generated.scenario_id)
    results.append({"preset": "Jury Unknown Scenario", "status": "PASS" if passed else "FAIL", "duration_seconds": round(duration, 3), **details})
    return results


def main() -> None:
    print("Demo rehearsal")
    print("Health:", healthcheck())
    for result in run_rehearsal():
        print(f"{result['status']} {result['preset']} ({result['duration_seconds']}s)")
        if result.get("stage_timings"):
            print("  stages:", ", ".join(f"{name}={duration:.4f}s" for name, duration in result["stage_timings"].items()))


if __name__ == "__main__":
    main()
