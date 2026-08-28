from pydantic import BaseModel, Field


class Hypothesis(BaseModel):
    hypothesis_id: str = ""
    label: str
    confidence: float = Field(ge=0.0, le=1.0)
    supporting_evidence: list[str] = Field(default_factory=list)
    contradicting_evidence: list[str] = Field(default_factory=list)


class RecommendedAction(BaseModel):
    action_id: str = ""
    action_type: str
    priority: int = Field(default=1, ge=1)
    urgency: str = "ROUTINE"
    description: str
    rationale: str = ""
    required_before_action: list[str] = Field(default_factory=list)
    evidence_basis: list[str] = Field(default_factory=list)
    safety_note: str = ""
    estimated_effort: str = "low"
    verification_step: str = ""


class DiagnosisResult(BaseModel):
    run_id: str = ""
    primary_hypothesis: str
    primary_confidence: float = Field(ge=0.0, le=1.0)
    secondary_hypotheses: list[Hypothesis] = Field(default_factory=list)
    diagnosis_status: str
    supporting_evidence: list[str] = Field(default_factory=list)
    contradicting_evidence: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    evidence_sufficiency_score: float = Field(ge=0.0, le=1.0)
    confidence_margin: float = Field(ge=0.0, le=1.0)
    reason_codes: list[str] = Field(default_factory=list)
    explanation: str
    limitations: list[str] = Field(default_factory=list)


class EvaluationResult(BaseModel):
    run_id: str = ""
    scenario_id: str = ""
    diagnosis_correct: bool | None = None
    top_hypothesis_correct: bool | None = None
    correct_abstention: bool | None = None
    diagnosis_score: float = Field(default=0.0, ge=0.0, le=1.0)
    evidence_sufficiency_score: float = Field(default=0.0, ge=0.0, le=1.0)
    evidence_efficiency_score: float = Field(default=0.0, ge=0.0, le=1.0)
    action_score: float = Field(default=0.0, ge=0.0, le=1.0)
    calibration_score: float = Field(default=0.0, ge=0.0, le=1.0)
    critic_score: float = Field(default=0.0, ge=0.0, le=1.0)
    unnecessary_tool_calls: int = 0
    missing_required_evidence: list[str] = Field(default_factory=list)
    unsupported_claims: list[str] = Field(default_factory=list)
    overall_score: float = Field(default=0.0, ge=0.0, le=1.0)
    failure_detected: bool = False
    failure_type: str | None = None
    failure_details: list[str] = Field(default_factory=list)


class FinalCriticFinding(BaseModel):
    finding_id: str
    severity: str
    category: str
    message: str
    status: str = "WARN"


class FinalCriticResult(BaseModel):
    status: str
    findings: list[FinalCriticFinding] = Field(default_factory=list)
    summary: str = ""


class FinalResult(BaseModel):
    run_id: str
    diagnosis: DiagnosisResult
    actions: list[RecommendedAction]
    final_critic: FinalCriticResult
    release_status: str
