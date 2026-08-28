from pydantic import BaseModel, Field


class SignalQuality(BaseModel):
    status: str = "GOOD"
    clipping_detected: bool = False
    missing_samples: int = Field(default=0, ge=0)
    invalid_values: int = Field(default=0, ge=0)
    excessive_noise: bool = False
    insufficient_sampling_rate: bool = False


class SensorWindow(BaseModel):
    window_id: int = Field(ge=0)
    sampling_rate_hz: float = Field(gt=0)
    samples: list[float] = Field(default_factory=list)


class SignalFeatures(BaseModel):
    window_id: int
    rms: float = 0.0
    kurtosis: float = 0.0
    crest_factor: float = 0.0
    dominant_frequency_hz: float = 0.0
    gmf_energy: float = 0.0
    sideband_energy: float = 0.0
    band_energy_low: float = 0.0
    band_energy_mid: float = 0.0
    band_energy_high: float = 0.0
    signal_quality: SignalQuality = Field(default_factory=SignalQuality)


class AnomalyEvent(BaseModel):
    event_id: str
    event_type: str = "anomaly_detected"
    run_id: str = ""
    window_id: int = -1
    asset_id: str = "gear_motor"
    anomaly_family: str
    severity: float = Field(ge=0.0, le=1.0)
    important_features: list[str] = Field(default_factory=list)
    reason_codes: list[str] = Field(default_factory=list)
    features: dict[str, object] = Field(default_factory=dict)
    payload: dict[str, object] = Field(default_factory=dict)
