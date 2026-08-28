from datetime import datetime, timezone

from pydantic import BaseModel, Field

from backend.models.anomaly import SignalQuality


class DiagnosticEvidence(BaseModel):
    run_id: str
    window_id: int
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    anomaly_detected: bool
    anomaly_family: str
    severity: float = Field(ge=0.0, le=1.0)
    important_features: list[str] = Field(default_factory=list)
    feature_values: dict[str, float] = Field(default_factory=dict)
    reason_codes: list[str] = Field(default_factory=list)
    signal_quality: SignalQuality
    supporting_visuals: list[str] = Field(default_factory=list)
    evidence_source: str = "edge_features"
    confidence: float = Field(ge=0.0, le=1.0)
    missing_evidence: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
