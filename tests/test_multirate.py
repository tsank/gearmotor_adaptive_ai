import numpy as np

from backend.models.anomaly import SensorWindow
from backend.models.scenario import ScenarioDefinition
from backend.models.signal import SensorTimeContext
from backend.services.replay import replay_store
from backend.services.signal_generation import GearMotorSignalGenerator
from backend.services.signal_processor import EdgeSignalProcessor


def make_scenario(missing=None):
    return ScenarioDefinition(scenario_id="MR", title="multi-rate", description="test", observable_symptoms=[], available_evidence=[], missing_evidence=missing or [], hidden_ground_truth="normal", expected_useful_evidence=[], minimum_sufficient_evidence=[], expected_behavior="test", target_failure_type="test", target_learning_layer="L1", random_seed=42)


def test_time_context_keeps_hf_burst_inside_sixty_second_lf_window():
    generated = GearMotorSignalGenerator(12800, 2).generate(make_scenario())
    context = generated.time_context
    assert len(generated.low_frequency_rpm) == 360
    assert context.lf_sample_interval_seconds == 5
    assert context.hf_burst_start >= context.window_start
    assert context.hf_burst_end <= context.window_end
    assert context.hf_duration_seconds == 2
    assert len(generated.vibration) == 25600


def test_lf_and_hf_share_seeded_operating_condition():
    first = GearMotorSignalGenerator(12800, 2).generate(make_scenario())
    second = GearMotorSignalGenerator(12800, 2).generate(make_scenario())
    assert np.array_equal(first.low_frequency_load, second.low_frequency_load)
    assert np.array_equal(first.vibration, second.vibration)


def test_hf_feature_windowing_uses_quarter_second_windows():
    generated = GearMotorSignalGenerator(12800, 2).generate(make_scenario())
    processor = EdgeSignalProcessor(12800)
    observations = replay_store._feature_observations(generated.vibration, 12800, processor)
    assert observations[0].end_seconds == 0.25
    assert observations[1].start_seconds == 0.125
    assert len(observations) == 15


def test_missing_lf_channel_and_hf_burst_are_explicit():
    generated = GearMotorSignalGenerator(12800, 2).generate(make_scenario(["temperature", "vibration_hf"]))
    assert generated.time_context.hf_burst_available is False
    assert generated.time_context.missing_lf_channels == ["temperature"]


def test_missing_hf_does_not_expose_visual_samples():
    record = replay_store.create("SCN-005", 12800, 2)
    replay_store.replay(record.run.run_id)
    assert record.windows[0].waveform_ds == []
    assert record.windows[0].stft == []
    assert record.windows[0].hf_feature_observations == []
