from datetime import datetime, timezone
from pydantic import BaseModel, Field


class FailureRecord(BaseModel):
    failure_id: str
    run_id: str
    scenario_id: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    failure_type: str
    failure_layer: str
    diagnosis_status: str
    predicted_diagnosis: str
    expected_diagnosis_if_available: str | None = None
    evaluation_score: float = Field(ge=0.0, le=1.0)
    diagnosis_score: float = Field(ge=0.0, le=1.0)
    evidence_sufficiency_score: float = Field(ge=0.0, le=1.0)
    evidence_efficiency_score: float = Field(ge=0.0, le=1.0)
    action_score: float = Field(ge=0.0, le=1.0)
    calibration_score: float = Field(ge=0.0, le=1.0)
    critic_score: float = Field(ge=0.0, le=1.0)
    tool_calls: int = 0
    evidence_requested: list[str] = Field(default_factory=list)
    evidence_acquired: list[str] = Field(default_factory=list)
    evidence_unavailable: list[str] = Field(default_factory=list)
    evidence_skipped: list[str] = Field(default_factory=list)
    top_hypothesis: str
    top_confidence: float = Field(ge=0.0, le=1.0)
    confidence_margin: float = Field(ge=0.0, le=1.0)
    critic_findings: list[str] = Field(default_factory=list)
    unsupported_claims: list[str] = Field(default_factory=list)
    missing_required_evidence: list[str] = Field(default_factory=list)
    failure_summary: str
    likely_cause: str
    recommended_learning_action: str
    ground_truth_available: bool
    policy_version: str
    scenario_context_signature: str


class LearningProposal(BaseModel):
    proposal_id: str
    failure_ids: list[str]
    learning_layer: str
    proposal_type: str
    context_signature: str
    current_policy: dict[str, object]
    proposed_policy: dict[str, object]
    reason: str
    supporting_metrics: dict[str, float] = Field(default_factory=dict)
    expected_benefit: str
    risk: str
    validation_required: list[str] = Field(default_factory=list)
    validation_results: dict[str, object] = Field(default_factory=dict)
    approval_status: str = "PROPOSED"


class WorkflowReward(BaseModel):
    run_id: str
    workflow_id: str
    context_signature: str
    diagnosis_reward: float = Field(ge=0.0, le=1.0)
    sufficiency_reward: float = Field(ge=0.0, le=1.0)
    action_reward: float = Field(ge=0.0, le=1.0)
    critic_reward: float = Field(ge=0.0, le=1.0)
    tool_cost_penalty: float = Field(ge=0.0, le=1.0)
    latency_penalty: float = Field(ge=0.0, le=1.0)
    over_retrieval_penalty: float = Field(ge=0.0, le=1.0)
    total_reward: float


class PolicyVersion(BaseModel):
    version: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    workflows: dict[str, list[str]] = Field(default_factory=dict)
    calibration: dict[str, float] = Field(default_factory=dict)
    change_reason: str = "initial"


class BeforeAfterResult(BaseModel):
    run_id: str
    policy_before: str
    policy_after: str
    before_metrics: dict[str, float]
    after_metrics: dict[str, float]
    delta_metrics: dict[str, float]
    validation: dict[str, object] = Field(default_factory=dict)


class LearningMetrics(BaseModel):
    failure_count: int
    proposal_count: int
    applied_policy_version: str
    success_rate: float = Field(ge=0.0, le=1.0)
    diagnosis_accuracy: float = Field(ge=0.0, le=1.0)
    correct_abstention_rate: float = Field(ge=0.0, le=1.0)
    evidence_sufficiency: float = Field(ge=0.0, le=1.0)
    average_tool_calls: float = Field(ge=0.0)
    average_latency: float = Field(ge=0.0)
    over_retrieval_rate: float = Field(ge=0.0, le=1.0)
    calibration_error: float = Field(ge=0.0, le=1.0)
    workflow_reward: float = 0.0
