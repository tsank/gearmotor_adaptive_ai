import operator
from typing import Annotated, TypedDict

from backend.models.diagnostic import DiagnosticEvidence
from backend.models.evidence import EvidenceItem


class HypothesisState(TypedDict, total=False):
    hypothesis_id: str
    label: str
    description: str
    prior_confidence: float
    current_confidence: float
    supporting_evidence: list[str]
    contradicting_evidence: list[str]
    missing_discriminative_evidence: list[str]
    status: str


class EvidenceSufficiency(TypedDict, total=False):
    status: str
    score: float
    covered_questions: list[str]
    missing_discriminative_evidence: list[str]
    conflicting_evidence: list[str]
    reason: str


class CriticFinding(TypedDict, total=False):
    finding_id: str
    category: str
    severity: str
    message: str
    evidence_ids: list[str]


class OrchestrationState(TypedDict, total=False):
    run_id: str
    scenario_id: str
    diagnostic_evidence: list[DiagnosticEvidence]
    asset_context: dict[str, object]
    operating_context: dict[str, object]
    maintenance_context: dict[str, object]
    hypotheses: list[HypothesisState]
    active_hypotheses: list[str]
    evidence_requested: list[str]
    evidence_acquired: list[EvidenceItem]
    evidence_unavailable: list[str]
    evidence_conflicts: list[str]
    evidence_sufficiency: EvidenceSufficiency
    confidence_state: dict[str, object]
    confidence_history: list[dict[str, float]]
    current_plan: dict[str, object]
    next_action: str
    iteration_count: int
    max_iterations: int
    warnings: list[str]
    critic_findings: list[CriticFinding]
    closure_status: str
    termination_reason: str
    node_status: dict[str, str]
    events: Annotated[list[dict[str, object]], operator.add]
    metrics: dict[str, float]
    diagnosis: dict[str, object]
    recommended_actions: list[dict[str, object]]
    final_critic: dict[str, object]
    release_status: str
    policy_version: str
    workflow_policy: dict[str, list[str]]
    context_signature: str
    trace: list[dict[str, object]]
    node_timings: dict[str, float]
