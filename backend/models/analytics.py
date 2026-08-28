from pydantic import BaseModel, Field


class AuditEvent(BaseModel):
    event_id: str
    event_type: str
    timestamp: str
    actor_type: str = "SYSTEM"
    actor_id: str = "system"
    object_type: str
    object_id: str
    previous_state: str | None = None
    new_state: str | None = None
    reason: str = ""
    metadata: dict[str, object] = Field(default_factory=dict)


class RegressionFinding(BaseModel):
    metric: str
    severity: str
    before: float
    after: float
    delta: float
    message: str


class CalibrationBucket(BaseModel):
    bucket: str
    sample_count: int
    mean_predicted_confidence: float
    observed_accuracy: float
    calibration_gap: float


class PolicyExperiment(BaseModel):
    experiment_id: str
    policy_a: str
    policy_b: str
    scenario_ids: list[str]
    repetitions: int = 1
    status: str = "COMPLETED"
    results: dict[str, object] = Field(default_factory=dict)
    regression_findings: list[RegressionFinding] = Field(default_factory=list)


class BatchRequest(BaseModel):
    scenario_ids: list[str] = Field(default_factory=lambda: ["SCN-001", "SCN-002", "SCN-003", "SCN-004", "SCN-005"])
    repetitions: int = Field(default=3, ge=1, le=20)
    policy_version: str | None = None
    seed_strategy: str = "scenario_seed"
