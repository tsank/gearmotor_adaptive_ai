import numpy as np

from backend.models.scenario import ScenarioDefinition
from backend.models.anomaly import SensorWindow
from backend.services.signal_generation import GearMotorSignalGenerator
from backend.services.signal_processor import EdgeSignalProcessor


def scenario(scenario_id: str, ground_truth: str, seed: int) -> ScenarioDefinition:
    return ScenarioDefinition(
        scenario_id=scenario_id, title=scenario_id, description="test", observable_symptoms=[],
        available_evidence=[], missing_evidence=[], hidden_ground_truth=ground_truth,
        expected_useful_evidence=[], minimum_sufficient_evidence=[], expected_behavior="test",
        target_failure_type="test", target_learning_layer="L1", random_seed=seed,
    )


def test_signal_generation_is_deterministic() -> None:
    generator = GearMotorSignalGenerator(sampling_rate_hz=800, duration_seconds=1)
    first = generator.generate(scenario("a", "incipient_gear_tooth_damage", 10))
    second = generator.generate(scenario("a", "incipient_gear_tooth_damage", 10))
    assert np.array_equal(first.vibration, second.vibration)
    assert np.array_equal(first.temperature, second.temperature)


def test_scenarios_have_different_feature_patterns() -> None:
    generator = GearMotorSignalGenerator(sampling_rate_hz=3200, duration_seconds=1)
    processor = EdgeSignalProcessor(3200)
    gear, _ = processor.process(SensorWindow(window_id=0, sampling_rate_hz=3200, samples=generator.generate(scenario("a", "incipient_gear_tooth_damage", 1)).vibration.tolist()))
    normal, _ = processor.process(SensorWindow(window_id=0, sampling_rate_hz=3200, samples=generator.generate(scenario("b", "normal", 1)).vibration.tolist()))
    assert gear.kurtosis != normal.kurtosis or gear.gmf_energy != normal.gmf_energy


def test_feature_extraction_and_stft_shape() -> None:
    processor = EdgeSignalProcessor(12800)
    features, stft = processor.process(SensorWindow(window_id=4, sampling_rate_hz=12800, samples=np.sin(np.arange(12800) * 2 * np.pi * 30 / 12800).tolist()))
    assert features.rms > 0
    assert features.dominant_frequency_hz == 30
    assert len(stft) <= 64 and len(stft[0]) <= 80


def test_signal_quality_checks() -> None:
    quality = EdgeSignalProcessor(500).check_quality(np.array([0.0, np.nan, 5.0]))
    assert quality.status == "WARNING"
    assert quality.invalid_values == 1
    assert quality.clipping_detected
    assert quality.insufficient_sampling_rate
