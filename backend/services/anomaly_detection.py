"""Feature-only anomaly detection and sparse anomaly-state tracking."""

from dataclasses import dataclass
from statistics import mean, pstdev
from uuid import uuid4

from backend.models.anomaly import AnomalyEvent, SignalFeatures
from backend.models.diagnostic import DiagnosticEvidence

FEATURE_NAMES = ("rms", "kurtosis", "crest_factor", "gmf_energy", "sideband_energy", "band_energy_high")


@dataclass(frozen=True)
class BaselineProfile:
    features: dict[str, dict[str, float]]
    dominant_frequency_hz: float
    dominant_frequency_tolerance_hz: float
    temperature_range: tuple[float, float] = (50.0, 65.0)
    current_range: tuple[float, float] = (7.0, 9.0)


class BaselineRepository:
    def __init__(self, profile: BaselineProfile | None = None) -> None:
        self.profile = profile or BaselineProfile(
            features={
                "rms": {"mean": 0.125, "std": 0.008},
                "kurtosis": {"mean": 2.5, "std": 0.35},
                "crest_factor": {"mean": 3.2, "std": 0.45},
                "gmf_energy": {"mean": 0.0032, "std": 0.00025},
                "sideband_energy": {"mean": 0.00008, "std": 0.00006},
                "band_energy_high": {"mean": 0.0116, "std": 0.0015},
            },
            dominant_frequency_hz=30.0,
            dominant_frequency_tolerance_hz=45.0,
        )

    def as_dict(self) -> dict[str, object]:
        return {"features": self.profile.features, "dominant_frequency_hz": self.profile.dominant_frequency_hz, "dominant_frequency_tolerance_hz": self.profile.dominant_frequency_tolerance_hz, "temperature_range": self.profile.temperature_range, "current_range": self.profile.current_range}

    def rebuild(self) -> BaselineProfile:
        from backend.models.anomaly import SensorWindow
        from backend.models.scenario import ScenarioDefinition
        from backend.services.signal_generation import GearMotorSignalGenerator
        from backend.services.signal_processor import EdgeSignalProcessor

        generator = GearMotorSignalGenerator(12_800.0, 1.0)
        processor = EdgeSignalProcessor(12_800.0)
        measurements: dict[str, list[float]] = {name: [] for name in FEATURE_NAMES}
        for seed in (101, 202, 303):
            scenario = ScenarioDefinition(scenario_id=f"BASE-{seed}", title="Normal baseline", description="Generated normal baseline sample", observable_symptoms=[], available_evidence=[], missing_evidence=[], hidden_ground_truth="normal", expected_useful_evidence=[], minimum_sufficient_evidence=[], expected_behavior="normal", target_failure_type="baseline", target_learning_layer="L1", random_seed=seed)
            generated = generator.generate(scenario)
            extracted, _ = processor.process(SensorWindow(window_id=0, sampling_rate_hz=12_800, samples=generated.vibration.tolist()))
            for name in FEATURE_NAMES:
                measurements[name].append(float(getattr(extracted, name)))
        self.profile = BaselineProfile(features={name: {"mean": mean(values), "std": max(pstdev(values), abs(mean(values)) * 0.05, 1e-8)} for name, values in measurements.items()}, dominant_frequency_hz=30.0, dominant_frequency_tolerance_hz=45.0)
        return self.profile


@dataclass(frozen=True)
class DetectionResult:
    anomaly_detected: bool
    severity: float
    anomaly_family: str
    important_features: list[str]
    reason_codes: list[str]
    per_feature_scores: dict[str, float]
    detector: str


class AnomalyDetector:
    def __init__(self, baseline: BaselineRepository | None = None, z_threshold: float = 3.0) -> None:
        self.baseline = baseline or BaselineRepository()
        self.z_threshold = z_threshold

    def detect(self, features: SignalFeatures) -> DetectionResult:
        quality = features.signal_quality
        if quality.status != "GOOD":
            reasons = ["SENSOR_QUALITY_WARNING"]
            if quality.clipping_detected: reasons.append("SIGNAL_CLIPPING")
            if quality.invalid_values: reasons.append("MISSING_OR_INVALID_SAMPLES")
            if quality.excessive_noise: reasons.append("EXCESSIVE_NOISE")
            return DetectionResult(True, 0.9, "SIGNAL_QUALITY_ANOMALY", [], reasons, {}, "quality_rules")

        values = {name: float(getattr(features, name)) for name in FEATURE_NAMES}
        scores = {}
        reasons = []
        for name, value in values.items():
            profile = self.baseline.profile.features[name]
            spread = max(profile["std"], abs(profile["mean"]) * 0.05, 1e-8)
            scores[name] = max(0.0, (value - profile["mean"]) / spread)
        if features.rms > 0.18: reasons.append("RMS_HIGH")
        if features.kurtosis > 4.0: reasons.append("KURTOSIS_HIGH")
        if features.crest_factor > 4.2: reasons.append("CREST_FACTOR_HIGH")
        if features.gmf_energy > 0.0045: reasons.append("GMF_ENERGY_HIGH")
        if features.sideband_energy > 0.001: reasons.append("SIDEBAND_ENERGY_HIGH")
        if features.band_energy_high > 0.014 and features.rms > 0.115: reasons.append("BROADBAND_ENERGY_HIGH")
        if features.crest_factor > 4.0 or features.kurtosis > 4.0: reasons.append("IMPULSIVE_PATTERN")
        if features.crest_factor > 4.8 and features.sideband_energy < 0.001 and features.gmf_energy < 0.0045:
            reasons.append("BEARING_IMPACT_PATTERN")
        if abs(features.dominant_frequency_hz - self.baseline.profile.dominant_frequency_hz) > 300: reasons.append("DOMINANT_FREQUENCY_SHIFT")

        family = "NORMAL"
        if "BEARING_IMPACT_PATTERN" in reasons:
            family = "BEARING_FAILURE_PATTERN"
        elif "SIDEBAND_ENERGY_HIGH" in reasons or "GMF_ENERGY_HIGH" in reasons:
            family = "GEAR_MESH_ANOMALY"
        elif features.rms > 0.18 and features.dominant_frequency_hz < 100:
            family = "MISALIGNMENT_PATTERN"
        elif "BROADBAND_ENERGY_HIGH" in reasons:
            family = "LUBRICATION_DEGRADATION_PATTERN"
        elif features.dominant_frequency_hz > 1000:
            family = "SENSOR_FAULT_PATTERN"
        severity = min(1.0, max([0.0, *[min(1.0, score / 8.0) for score in scores.values()]]))
        severity = max(severity, 0.35 if reasons else 0.0)
        return DetectionResult(bool(reasons), severity, family, [name for name, score in scores.items() if score >= 2.0], reasons, scores, "statistical_baseline_and_rules")

    def evidence(self, run_id: str, features: SignalFeatures, missing_evidence: list[str] | None = None) -> DiagnosticEvidence:
        result = self.detect(features)
        values = {name: float(getattr(features, name)) for name in FEATURE_NAMES}
        missing = missing_evidence or []
        confidence = max(0.1, min(1.0, 0.85 - (0.12 * len(missing))))
        if result.anomaly_family == "SIGNAL_QUALITY_ANOMALY": confidence = 0.25
        return DiagnosticEvidence(run_id=run_id, window_id=features.window_id, anomaly_detected=result.anomaly_detected, anomaly_family=result.anomaly_family, severity=result.severity, important_features=result.important_features, feature_values=values, reason_codes=result.reason_codes, signal_quality=features.signal_quality, supporting_visuals=[result.anomaly_family.lower()], confidence=confidence, missing_evidence=missing, notes=[f"detector={result.detector}"])


class AnomalyStateTracker:
    def __init__(self, onset_threshold: float = 0.5, recovery_windows: int = 2) -> None:
        self.state = "NORMAL"
        self.family = "NORMAL"
        self.recovery_windows = recovery_windows
        self._recovery_count = 0
        self.onset_threshold = onset_threshold

    def update(self, run_id: str, result: DetectionResult) -> list[AnomalyEvent]:
        target = "ANOMALOUS" if result.anomaly_detected and result.severity >= self.onset_threshold else "WATCH" if result.anomaly_detected else "NORMAL"
        if target == "NORMAL" and self.state != "NORMAL":
            self._recovery_count += 1
            if self._recovery_count < self.recovery_windows: return []
        else: self._recovery_count = 0
        if target == self.state and result.anomaly_family == self.family: return []
        previous, self.state, self.family = self.state, target, result.anomaly_family
        event_type = "anomaly_state_changed"
        if target == "ANOMALOUS" and previous in {"WATCH", "NORMAL"}: event_type = "anomaly_escalated" if previous == "WATCH" else "anomaly_detected"
        elif target == "NORMAL" and previous != "NORMAL": event_type = "anomaly_recovered"
        return [AnomalyEvent(event_id=str(uuid4()), event_type=event_type, run_id=run_id, window_id=-1, anomaly_family=result.anomaly_family, severity=result.severity, important_features=result.important_features, reason_codes=result.reason_codes, payload={"previous_state": previous, "new_state": target})]
