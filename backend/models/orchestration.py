from pydantic import BaseModel, Field

from backend.models.diagnostic import DiagnosticEvidence


class OrchestrationRequest(BaseModel):
    run_id: str
    scenario_id: str = "jury"
    diagnostic_evidence: list[DiagnosticEvidence] = Field(min_length=1)
    max_iterations: int = Field(default=3, ge=1, le=6)