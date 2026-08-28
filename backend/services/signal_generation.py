"""Understandable, deterministic synthetic gear-motor signal model."""

from dataclasses import dataclass

import numpy as np

from backend.models.scenario import ScenarioDefinition
from backend.models.signal import LFAnomalyPoint, SensorTimeContext


@dataclass(frozen=True)
class GeneratedSignal:
    vibration: np.ndarray
    rpm: np.ndarray
    temperature: np.ndarray
    motor_current: np.ndarray
    sampling_rate_hz: float
    duration_seconds: float
    seed: int
    low_frequency_time_seconds: np.ndarray
    low_frequency_rpm: np.ndarray
    low_frequency_temperature: np.ndarray
    low_frequency_motor_current: np.ndarray
    low_frequency_load: np.ndarray
    time_context: SensorTimeContext
    lf_anomaly_points: list[LFAnomalyPoint]


class GearMotorSignalGenerator:
    """Generate repeatable telemetry; this is a useful demo model, not a physics simulator."""

    def __init__(self, sampling_rate_hz: float = 12_800.0, duration_seconds: float = 2.0) -> None:
        self.sampling_rate_hz = sampling_rate_hz
        self.duration_seconds = duration_seconds

    def generate(self, scenario: ScenarioDefinition) -> GeneratedSignal:
        sample_count = int(self.sampling_rate_hz * self.duration_seconds)
        time = np.arange(sample_count, dtype=np.float64) / self.sampling_rate_hz
        rng = np.random.default_rng(scenario.random_seed)
        shaft_hz = 30.0
        gear_mesh_hz = shaft_hz * 16.0
        fault = scenario.metadata.get("signal_profile", scenario.hidden_ground_truth)

        lf_time = np.arange(360, dtype=np.float64) * 5.0
        lf_rpm = np.full(360, shaft_hz * 60.0) + rng.normal(0.0, 0.15, 360)
        lf_temperature = 55.0 + 0.3 * np.sin(2 * np.pi * lf_time / 1800)
        lf_load = np.full(360, 0.65) + 0.03 * np.sin(2 * np.pi * lf_time / 900)
        lf_current = np.full(360, 8.0) + rng.normal(0.0, 0.05, 360)
        if fault == "post_maintenance_misalignment":
            active = lf_time >= 900
            lf_current += active * 0.45
            lf_load += active * 0.08
            lf_rpm[active] += 2.0
        elif fault == "lubrication_degradation":
            lf_temperature += 10.0 * lf_time / 1800
            lf_current += 0.25 * lf_time / 1800
        elif fault == "accelerometer_fault":
            lf_current += 0.0
        elif fault == "bearing_failure":
            lf_temperature += 5.0 * lf_time / 1800
        lf_temperature += rng.normal(0.0, 0.03, 360)

        vibration = 0.12 * np.sin(2 * np.pi * shaft_hz * time)
        vibration += 0.08 * np.sin(2 * np.pi * gear_mesh_hz * time)
        vibration += 0.035 * np.sin(2 * np.pi * gear_mesh_hz * 2 * time)
        vibration += rng.normal(0.0, 0.025, sample_count)

        if fault == "incipient_gear_tooth_damage":
            impulses = np.zeros(sample_count)
            impulse_spacing = max(1, int(self.sampling_rate_hz / shaft_hz))
            impulses[::impulse_spacing] = 0.45
            vibration += impulses + 0.12 * np.sin(2 * np.pi * (gear_mesh_hz + shaft_hz) * time)
        elif fault == "post_maintenance_misalignment":
            vibration += 0.22 * np.sin(2 * np.pi * shaft_hz * time + 0.3)
            vibration += 0.10 * np.sin(2 * np.pi * 2 * shaft_hz * time)
        elif fault == "lubrication_degradation":
            vibration += rng.normal(0.0, 0.04, sample_count) * (1.0 + time / self.duration_seconds)
        elif fault == "bearing_failure":
            impulse_spacing = max(1, int(self.sampling_rate_hz / shaft_hz))
            impulses = np.zeros(sample_count)
            impulses[::impulse_spacing] = 0.5
            vibration += impulses + 0.08 * np.sin(2 * np.pi * 620.0 * time)
        elif fault == "accelerometer_fault":
            vibration = 1.4 * np.sin(2 * np.pi * 1700.0 * time) + rng.normal(0.0, 0.35, sample_count)
        elif fault == "undiscriminated_known_fault":
            vibration += 0.07 * np.sin(2 * np.pi * 2.5 * shaft_hz * time)

        rpm = np.full(sample_count, shaft_hz * 60.0) + rng.normal(0.0, 0.15, sample_count)
        temperature = 55.0 + 0.3 * np.sin(2 * np.pi * time / self.duration_seconds)
        if fault == "lubrication_degradation":
            temperature += 8.0 * time / self.duration_seconds
        elif fault == "bearing_failure":
            temperature += 5.0 * time / self.duration_seconds
        temperature += rng.normal(0.0, 0.03, sample_count)
        motor_current = np.full(sample_count, 8.0) + rng.normal(0.0, 0.05, sample_count)
        if fault == "post_maintenance_misalignment":
            motor_current += 0.45
        elif fault == "incipient_gear_tooth_damage":
            motor_current += 0.15 * np.sin(2 * np.pi * shaft_hz * time)

        from datetime import datetime, timedelta, timezone
        window_start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        missing = set(scenario.missing_evidence)
        missing_lf = [channel for channel in ("rpm", "motor_current", "temperature", "load") if channel in missing]
        burst_offsets = {"post_maintenance_misalignment": 1105.0, "lubrication_degradation": 1200.0, "bearing_failure": 1050.0, "accelerometer_fault": 900.0, "incipient_gear_tooth_damage": 600.0}.get(fault, 900.0)
        capture_index = min(len(lf_load) - 1, int(burst_offsets / 5))
        vibration *= 0.9 + 0.1 * float(lf_load[capture_index])
        time_context = SensorTimeContext(window_start=window_start, window_end=window_start + timedelta(seconds=1800), hf_burst_start=window_start + timedelta(seconds=burst_offsets), hf_burst_end=window_start + timedelta(seconds=burst_offsets + self.duration_seconds), hf_sampling_rate_hz=self.sampling_rate_hz, hf_duration_seconds=self.duration_seconds, hf_burst_available="vibration_hf" not in missing, missing_lf_channels=missing_lf)
        thresholds = {"rpm": (1800.0, "RPM_INSTABILITY"), "motor_current": (8.3, "CURRENT_HIGH"), "temperature": (62.0, "TEMPERATURE_DRIFT"), "load": (0.78, "LOAD_EXCURSION")}
        arrays = {"rpm": lf_rpm, "motor_current": lf_current, "temperature": lf_temperature, "load": lf_load}
        lf_anomalies = [LFAnomalyPoint(timestamp=window_start + timedelta(seconds=float(offset)), channel=channel, value=float(value), score=float(abs(value - thresholds[channel][0]) / max(abs(thresholds[channel][0]), 1.0)), reason_code=thresholds[channel][1], severity="HIGH") for channel, values in arrays.items() if channel not in missing_lf for offset, value in zip(lf_time, values) if (value > thresholds[channel][0] if channel != "rpm" else abs(value - 1800) > 1.0)]
        return GeneratedSignal(vibration, rpm, temperature, motor_current, self.sampling_rate_hz, self.duration_seconds, scenario.random_seed, lf_time, lf_rpm, lf_temperature, lf_current, lf_load, time_context, lf_anomalies)
