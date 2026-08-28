import numpy as np

from backend.models.anomaly import SignalFeatures, SignalQuality
from backend.services.anomaly_detection import AnomalyDetector, AnomalyStateTracker, BaselineRepository


def features(**values: float) -> SignalFeatures:
    return SignalFeatures(window_id=1, **values)


def test_normal_signal_has_no_false_anomaly() -> None:
    result = AnomalyDetector().detect(features(rms=.125, kurtosis=2.5, crest_factor=3.2, gmf_energy=.0032, sideband_energy=.00008, band_energy_high=.012))
    assert not result.anomaly_detected
    assert result.anomaly_family == "NORMAL"


def test_gear_features_produce_gear_mesh_family() -> None:
    result = AnomalyDetector().detect(features(rms=.14, kurtosis=4.8, crest_factor=4.6, gmf_energy=.006, sideband_energy=.003, band_energy_high=.02))
    assert result.anomaly_family == "GEAR_MESH_ANOMALY"
    assert "SIDEBAND_ENERGY_HIGH" in result.reason_codes
    assert 0 <= result.severity <= 1


def test_misalignment_and_lubrication_patterns() -> None:
    detector = AnomalyDetector()
    misalignment = detector.detect(features(rms=.25, kurtosis=2, crest_factor=2.2, gmf_energy=.0032, sideband_energy=.0001, dominant_frequency_hz=30))
    lubrication = detector.detect(features(rms=.14, kurtosis=2.8, crest_factor=3.5, gmf_energy=.0032, sideband_energy=.0001, band_energy_high=.03))
    assert misalignment.anomaly_family == "MISALIGNMENT_PATTERN"
    assert lubrication.anomaly_family == "LUBRICATION_DEGRADATION_PATTERN"


def test_bad_quality_is_not_mechanical_fault() -> None:
    result = AnomalyDetector().detect(features(rms=2, kurtosis=8, crest_factor=8, signal_quality=SignalQuality(status="WARNING", excessive_noise=True)))
    assert result.anomaly_family == "SIGNAL_QUALITY_ANOMALY"


    def test_bearing_impacts_are_classified_as_bearing_failure():
        record = replay_store.create("SCN-006")
        replay_store.replay(record.run.run_id)
        result = AnomalyDetector().detect(record.windows[-1].features)
        assert result.anomaly_family == "BEARING_FAILURE_PATTERN"
        assert "BEARING_IMPACT_PATTERN" in result.reason_codes
    assert "EXCESSIVE_NOISE" in result.reason_codes


def test_hysteresis_requires_recovery_windows() -> None:
    tracker = AnomalyStateTracker(recovery_windows=2)
    anomaly = AnomalyDetector().detect(features(rms=.25, kurtosis=2, crest_factor=2.2, gmf_energy=.0032, sideband_energy=.0001))
    normal = AnomalyDetector().detect(features(rms=.125, kurtosis=2.5, crest_factor=3.2, gmf_energy=.0032, sideband_energy=.00008, band_energy_high=.012))
    assert tracker.update("run", anomaly)[0].event_type == "anomaly_detected"
    assert tracker.update("run", normal) == []
    assert tracker.update("run", normal)[0].event_type == "anomaly_recovered"


def test_baseline_rebuild_is_deterministic_and_normal() -> None:
    first = BaselineRepository()
    second = BaselineRepository()
    assert first.rebuild().features == second.rebuild().features
    assert set(first.as_dict()["features"]) >= {"rms", "gmf_energy", "sideband_energy"}
