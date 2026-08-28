from backend.learning.analytics import LearningAnalytics
from backend.models.diagnosis import EvaluationResult
from backend.models.learning import FailureRecord


def test_calibration_curve_has_ten_buckets() -> None:
    result = LearningAnalytics().calibration_curve([EvaluationResult(run_id="r", scenario_id="s", diagnosis_correct=True, calibration_score=.2)])
    assert len(result["buckets"]) == 10
    assert result["buckets"][2].sample_count == 1


def test_comparison_does_not_call_neutral_improvement() -> None:
    result = LearningAnalytics.compare({"tool_calls": 2}, {"tool_calls": 2})
    assert result["tool_calls"]["delta"] == 0
    assert result["tool_calls"]["improved"] is False


def test_regression_flags_blocking_accuracy_drop() -> None:
    findings = LearningAnalytics.regressions({"diagnosis_score": .9}, {"diagnosis_score": .7})
    assert findings[0].severity == "BLOCKING"
