from datetime import datetime, timedelta, timezone

from pydantic import BaseModel, Field, model_validator

from backend.models.anomaly import SignalFeatures, SignalQuality


class SignalGenerateRequest(BaseModel):
    scenario_id: str
    sampling_rate_hz: float = Field(default=12_800.0, gt=0)
    duration_seconds: float = Field(default=2.0, gt=0, le=2.0)


class SensorTimeContext(BaseModel):
    window_start: datetime
    window_end: datetime
    lf_sample_interval_seconds: float = Field(default=5.0, gt=0)
    lf_sample_count: int = Field(default=360, gt=0)
    hf_burst_start: datetime
    hf_burst_end: datetime
    hf_sampling_rate_hz: float = Field(gt=0)
    hf_duration_seconds: float = Field(gt=0)
    hf_burst_available: bool = True
    missing_lf_channels: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def burst_must_fit_window(self) -> "SensorTimeContext":
        if not self.window_start <= self.hf_burst_start < self.hf_burst_end <= self.window_end:
            raise ValueError("HF burst must be inside the LF context window")
        return self


class SignalSummary(BaseModel):
    run_id: str
    scenario_id: str
    sampling_rate_hz: float
    duration_seconds: float
    sample_count: int
    window_seconds: float
    step_seconds: float
    signal_quality: SignalQuality
    time_context: SensorTimeContext | None = None
    lf_anomaly_points: list[dict[str, object]] = Field(default_factory=list)


class HFFeatureObservation(BaseModel):
    start_seconds: float
    end_seconds: float
    features: SignalFeatures
    anomaly_detected: bool = False
    anomaly_score: float = Field(default=0.0, ge=0.0, le=1.0)
    reason_codes: list[str] = Field(default_factory=list)


class LFAnomalyPoint(BaseModel):
    timestamp: datetime
    channel: str
    value: float
    score: float = Field(ge=0.0)
    reason_code: str
    severity: str


class VisualizationWindow(BaseModel):
    window_id: int
    start_seconds: float
    end_seconds: float
    waveform_ds: list[float] = Field(max_length=1000)
    stft: list[list[float]] = Field(default_factory=list)
    features: SignalFeatures
    signal_quality: SignalQuality
    telemetry: dict[str, list[float]] = Field(default_factory=dict)
    anomaly_onset: bool = False
    time_context: SensorTimeContext | None = None
    hf_feature_observations: list[HFFeatureObservation] = Field(default_factory=list)
    stft_frequency_hz: list[float] = Field(default_factory=list)
    stft_time_seconds: list[float] = Field(default_factory=list)
    gmf_hz: float = 480.0
    sideband_frequencies_hz: list[float] = Field(default_factory=lambda: [450.0, 510.0])
    lf_anomaly_points: list[LFAnomalyPoint] = Field(default_factory=list)


class ReplayRequest(BaseModel):
    window_seconds: float = Field(default=1.0, gt=0, le=5.0)
    step_seconds: float = Field(default=0.5, gt=0, le=5.0)


class ReplayResponse(BaseModel):
    run_id: str
    status: str
    windows: list[VisualizationWindow]
    events: list[dict[str, object]]
