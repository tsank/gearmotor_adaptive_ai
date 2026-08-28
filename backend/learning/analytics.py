from collections import defaultdict
from statistics import mean
from uuid import uuid4

from backend.models.analytics import CalibrationBucket, PolicyExperiment, RegressionFinding
from backend.models.learning import BeforeAfterResult
from backend.learning.policy_store import policy_store
from backend.storage.database import sqlite_database


class LearningAnalytics:
    def calibration_curve(self, evaluations: list[object]) -> dict[str, object]:
        buckets: dict[int, list[object]] = defaultdict(list)
        for item in evaluations:
            if item.diagnosis_correct is not None:
                buckets[min(9, int(item.calibration_score * 10))].append(item)
        rows = []
        for index in range(10):
            values = buckets[index]
            predicted = mean([1 - item.calibration_score for item in values]) if values else 0.0
            accuracy = mean([1.0 if item.diagnosis_correct else 0.0 for item in values]) if values else 0.0
            rows.append(CalibrationBucket(bucket=f"{index / 10:.1f}-{(index + 1) / 10:.1f}", sample_count=len(values), mean_predicted_confidence=predicted, observed_accuracy=accuracy, calibration_gap=abs(predicted - accuracy)))
        samples = [row for row in rows if row.sample_count]
        ece = sum(row.calibration_gap * row.sample_count for row in samples) / sum(row.sample_count for row in samples) if samples else 0.0
        return {"buckets": rows, "ece": ece}

    @staticmethod
    def compare(before: dict[str, float], after: dict[str, float]) -> dict[str, object]:
        metrics = {}
        for key in sorted(set(before) | set(after)):
            old, new = float(before.get(key, 0.0)), float(after.get(key, 0.0))
            delta = new - old
            percentage = delta / abs(old) if old else None
            metrics[key] = {"before": old, "after": new, "delta": delta, "percentage_change": percentage, "improved": delta > 0}
        return metrics

    @staticmethod
    def regressions(before: dict[str, float], after: dict[str, float]) -> list[RegressionFinding]:
        findings = []
        for metric in ("diagnosis_score", "evidence_sufficiency_score", "correct_abstention_rate", "critic_blocks", "calibration_error"):
            old, new = float(before.get(metric, 0.0)), float(after.get(metric, 0.0))
            worse = new < old if metric != "calibration_error" else new > old
            if worse:
                severity = "BLOCKING" if metric in {"diagnosis_score", "correct_abstention_rate"} else "WARNING"
                findings.append(RegressionFinding(metric=metric, severity=severity, before=old, after=new, delta=new - old, message=f"{metric} regressed."))
        return findings

    def clusters(self, failures: list[object]) -> list[dict[str, object]]:
        grouped: dict[str, list[object]] = defaultdict(list)
        for failure in failures:
            grouped[f"{failure.failure_type}|{failure.scenario_context_signature}|{','.join(sorted(failure.critic_findings))}"] .append(failure)
        return [{"cluster_id": key, "run_count": len(items), "dominant_failure_type": items[0].failure_type, "dominant_context": items[0].scenario_context_signature, "common_missing_evidence": sorted({value for item in items for value in item.missing_required_evidence}), "average_score": mean(item.evaluation_score for item in items), "recommended_learning_layer": items[0].failure_layer, "recurring": len(items) >= 3} for key, items in grouped.items()]

    def experiment(self, scenario_ids: list[str], repetitions: int, policy_a: str, policy_b: str) -> PolicyExperiment:
        from backend.services.replay import replay_store
        from backend.orchestration.service import orchestration_store
        from backend.evaluation import evaluator
        results = {"policy_a": [], "policy_b": []}
        policies = {"policy_a": next(item for item in policy_store.history() if item.version == policy_a), "policy_b": next(item for item in policy_store.history() if item.version == policy_b)}
        for arm, policy in policies.items():
            for scenario_id in scenario_ids:
                for _ in range(repetitions):
                    record = replay_store.create(scenario_id, 800, 1)
                    replay_store.replay(record.run.run_id)
                    state = orchestration_store.investigate(f"experiment-{record.run.run_id}", scenario_id, record.evidence, workflow_policy=policy.workflows, policy_version=policy.version)
                    evaluation = evaluator.evaluate(state)
                    results[arm].append({"overall_score": evaluation.overall_score, "tool_calls": len(state.get("evidence_requested", [])), "sufficiency": evaluation.evidence_sufficiency_score})
        summary = {arm: {metric: {"mean": mean(item[metric] for item in values), "sample_count": len(values)} for metric in ("overall_score", "tool_calls", "sufficiency")} for arm, values in results.items()}
        experiment = PolicyExperiment(experiment_id=str(uuid4()), policy_a=policy_a, policy_b=policy_b, scenario_ids=scenario_ids, repetitions=repetitions, results=summary)
        sqlite_database.put("experiments", experiment.experiment_id, experiment.model_dump(mode="json"), experiment.model_dump()["experiment_id"])
        return experiment


learning_analytics = LearningAnalytics()
