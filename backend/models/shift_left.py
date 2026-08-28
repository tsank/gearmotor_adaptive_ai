from pydantic import BaseModel, Field


class SignalForecast(BaseModel):
    channel: str
    current_value: float | None = None
    forecast_horizon_minutes: float = 15.0
    forecast_values: list[float] = Field(default_factory=list)
    lower_interval: list[float] = Field(default_factory=list)
    upper_interval: list[float] = Field(default_factory=list)
    predicted_threshold_crossing: bool = False
    threshold_crossing_time_minutes: float | None = None
    threshold_crossing_range: str | None = None


class ChangePointFinding(BaseModel):
    channel: str
    detected: bool
    onset_timestamp: str | None = None
    onset_elapsed_seconds: float | None = None
    confidence: float = Field(ge=0.0, le=1.0)
    method: str = "rolling_mean_shift"
    interpretation: str


class ShiftLeftSummary(BaseModel):
    health_index: float = Field(ge=0.0, le=100.0)
    health_index_trend: str
    health_delta_recent: float
    health_contributors: list[str] = Field(default_factory=list)
    forecasts: list[SignalForecast] = Field(default_factory=list)
    earliest_change_point: ChangePointFinding | None = None
    change_points: list[ChangePointFinding] = Field(default_factory=list)
    intervention_horizon: str | None = None
    intervention_horizon_range: str | None = None
    evidence_sufficiency_status: str
    evidence_sufficiency_score: float = Field(ge=0.0, le=1.0)
    missing_evidence: list[str] = Field(default_factory=list)
    next_best_evidence: list[str] = Field(default_factory=list)
    hf_trigger_mode: str
    hf_trigger_time: str | None = None
    hf_trigger_reason: list[str] = Field(default_factory=list)
    context_notes: list[str] = Field(default_factory=list)
