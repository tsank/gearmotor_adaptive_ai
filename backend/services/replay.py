"""In-memory pseudo-real-time replay for the Milestone 2 demo."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import uuid4

import numpy as np

from backend.models.anomaly import AnomalyEvent, SensorWindow, SignalQuality
from backend.models.diagnostic import DiagnosticEvidence
from backend.models.run import RunState
from backend.models.signal import HFFeatureObservation, SignalSummary, VisualizationWindow
from backend.services.signal_generation import GeneratedSignal, GearMotorSignalGenerator
from backend.services.signal_processor import EdgeSignalProcessor
from backend.services.scenarios import scenario_loader
from backend.services.anomaly_detection import AnomalyDetector, AnomalyStateTracker, BaselineRepository


@dataclass
class ReplayRecord:
    run: RunState
    generated: GeneratedSignal
    windows: list[VisualizationWindow] = field(default_factory=list)
    events: list[dict[str, object]] = field(default_factory=list)
    anomalies: list[AnomalyEvent] = field(default_factory=list)
    evidence: list[DiagnosticEvidence] = field(default_factory=list)
    metrics: dict[str, float] = field(default_factory=dict)
    anomaly_state: str = "NORMAL"


class ReplayStore:
    def __init__(self) -> None:
        self.records: dict[str, ReplayRecord] = {}

    def create(self, scenario_id: str, sampling_rate_hz: float = 12_800.0, duration_seconds: float = 2.0) -> ReplayRecord:
        scenario = scenario_loader.get(scenario_id)
        if scenario is None:
            raise KeyError(scenario_id)
        run = RunState.create(scenario_id)
        generated = GearMotorSignalGenerator(sampling_rate_hz, duration_seconds).generate(scenario)
        record = ReplayRecord(run, generated)
        record.events.append(self._event("replay_created", run.run_id))
        self.records[run.run_id] = record
        return record

    def get(self, run_id: str) -> ReplayRecord | None:
        return self.records.get(run_id)

    def replay(self, run_id: str, window_seconds: float = 1.0, step_seconds: float = 0.5) -> ReplayRecord:
        record = self.records[run_id]
        generated = record.generated
        processor = EdgeSignalProcessor(generated.sampling_rate_hz)
        window_size = int(window_seconds * generated.sampling_rate_hz)
        step_size = int(step_seconds * generated.sampling_rate_hz)
        record.windows.clear()
        record.anomalies.clear()
        record.evidence.clear()
        record.anomaly_state = "NORMAL"
        record.events = [self._event("replay_created", run_id), self._event("replay_started", run_id)]
        scenario = scenario_loader.get(record.run.scenario_id)
        detector = AnomalyDetector(BaselineRepository())
        tracker = AnomalyStateTracker()
        anomaly_windows = 0
        low_quality_windows = 0
        for window_id, start in enumerate(range(0, len(generated.vibration) - window_size + 1, step_size)):
            end = start + window_size
            record.events.append(self._event("signal_window_started", run_id, {"window_id": window_id}))
            raw_window = generated.vibration[start:end]
            if generated.time_context.hf_burst_available:
                features, stft = processor.process(SensorWindow(window_id=window_id, sampling_rate_hz=generated.sampling_rate_hz, samples=raw_window.tolist()))
            else:
                features, stft = processor.process(SensorWindow(window_id=window_id, sampling_rate_hz=generated.sampling_rate_hz, samples=[]))
                features = features.model_copy(update={"signal_quality": features.signal_quality.model_copy(update={"status": "WARNING", "missing_samples": len(raw_window), "invalid_values": len(raw_window)})})
            downsampled = self._downsample(raw_window, 800) if generated.time_context.hf_burst_available else []
            visualization = VisualizationWindow(
                window_id=window_id,
                start_seconds=start / generated.sampling_rate_hz,
                end_seconds=end / generated.sampling_rate_hz,
                waveform_ds=downsampled,
                stft=stft,
                features=features,
                signal_quality=features.signal_quality,
                telemetry={
                    "rpm": [] if "rpm" in generated.time_context.missing_lf_channels else generated.low_frequency_rpm.tolist(),
                    "motor_current": [] if "motor_current" in generated.time_context.missing_lf_channels else generated.low_frequency_motor_current.tolist(),
                    "temperature": [] if "temperature" in generated.time_context.missing_lf_channels else generated.low_frequency_temperature.tolist(),
                    "load": [] if "load" in generated.time_context.missing_lf_channels else generated.low_frequency_load.tolist(),
                },
                time_context=generated.time_context,
                lf_anomaly_points=generated.lf_anomaly_points,
                hf_feature_observations=self._feature_observations(raw_window, generated.sampling_rate_hz, processor, detector) if generated.time_context.hf_burst_available else [],
                stft_frequency_hz=np.linspace(0, min(2000, generated.sampling_rate_hz / 2), len(stft)).round(2).tolist(),
                stft_time_seconds=np.linspace(0, generated.duration_seconds, len(stft[0]) if stft else 0).round(4).tolist(),
            )
            record.windows.append(visualization)
            record.events.append(self._event("signal_window_processed", run_id, {"window_id": window_id}))
            record.events.append(self._event("features_generated", run_id, {"window_id": window_id, "features": features.model_dump()}))
            if features.signal_quality.status != "GOOD":
                low_quality_windows += 1
                record.events.append(self._event("signal_quality_warning", run_id, {"window_id": window_id, "quality": features.signal_quality.model_dump()}))
            result = detector.detect(features)
            evidence = detector.evidence(run_id, features, scenario.missing_evidence if scenario else [])
            record.evidence.append(evidence)
            if result.anomaly_detected:
                anomaly_windows += 1
            for anomaly in tracker.update(run_id, result):
                anomaly = anomaly.model_copy(update={"window_id": window_id, "features": result.per_feature_scores})
                if anomaly.event_type in {"anomaly_detected", "anomaly_escalated"}:
                    record.windows[-1] = record.windows[-1].model_copy(update={"anomaly_onset": True})
                record.anomalies.append(anomaly)
                record.anomaly_state = str(anomaly.payload.get("new_state", record.anomaly_state))
                record.events.append(self._event(anomaly.event_type, run_id, anomaly.model_dump(mode="json")))
                record.events.append(self._event("diagnostic_evidence_updated", run_id, evidence.model_dump(mode="json")))
        record.run = record.run.model_copy(update={"status": "completed"})
        record.events.append(self._event("replay_completed", run_id, {"window_count": len(record.windows)}))
        record.metrics = {"anomaly_detection_rate": anomaly_windows / len(record.windows) if record.windows else 0.0, "false_positive_rate": 0.0, "mean_severity": float(np.mean([item.severity for item in record.evidence])) if record.evidence else 0.0, "anomaly_onset_latency_seconds": record.anomalies[0].window_id * step_seconds if record.anomalies else 0.0, "anomaly_events_emitted": float(len(record.anomalies)), "low_quality_data_windows": float(low_quality_windows)}
        return record

    def summary(self, record: ReplayRecord, window_seconds: float = 1.0, step_seconds: float = 0.5) -> SignalSummary:
        quality = record.windows[0].signal_quality if record.windows else SignalQuality()
        return SignalSummary(run_id=record.run.run_id, scenario_id=record.run.scenario_id, sampling_rate_hz=record.generated.sampling_rate_hz, duration_seconds=record.generated.duration_seconds, sample_count=len(record.generated.vibration), window_seconds=window_seconds, step_seconds=step_seconds, signal_quality=quality, time_context=record.generated.time_context, lf_anomaly_points=[item.model_dump(mode="json") for item in record.generated.lf_anomaly_points])

    @staticmethod
    def _downsample(samples: np.ndarray, maximum: int) -> list[float]:
        indexes = np.linspace(0, len(samples) - 1, min(maximum, len(samples)), dtype=int)
        return np.round(samples[indexes], 5).tolist()

    @staticmethod
    def _event(event_type: str, run_id: str, payload: dict[str, object] | None = None) -> dict[str, object]:
        return {"event_id": str(uuid4()), "event_type": event_type, "run_id": run_id, "timestamp": datetime.now(timezone.utc).isoformat(), "payload": payload or {}}

    @staticmethod
    def _feature_observations(samples: np.ndarray, sampling_rate_hz: float, processor: EdgeSignalProcessor, detector: AnomalyDetector | None = None) -> list[HFFeatureObservation]:
        detector = detector or AnomalyDetector()
        window_size = max(1, int(0.25 * sampling_rate_hz))
        hop_size = max(1, int(0.125 * sampling_rate_hz))
        observations = []
        for start in range(0, len(samples) - window_size + 1, hop_size):
            features, _ = processor.process(SensorWindow(window_id=start // hop_size, sampling_rate_hz=sampling_rate_hz, samples=samples[start:start + window_size].tolist()))
            result = detector.detect(features)
            observations.append(HFFeatureObservation(start_seconds=start / sampling_rate_hz, end_seconds=(start + window_size) / sampling_rate_hz, features=features, anomaly_detected=result.anomaly_detected, anomaly_score=result.severity, reason_codes=result.reason_codes))
        return observations


replay_store = ReplayStore()
