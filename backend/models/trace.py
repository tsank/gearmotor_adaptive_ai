from datetime import datetime, timezone
from pydantic import BaseModel, Field


class NodeTraceRecord(BaseModel):
    run_id: str
    node_id: str
    node_name: str
    stage: str
    status: str
    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    duration_ms: float | None = None
    input_summary: str = ""
    output_summary: str = ""
    decision_summary: str = ""
    evidence_in: list[str] = Field(default_factory=list)
    evidence_out: list[str] = Field(default_factory=list)
    confidence_before: float | None = None
    confidence_after: float | None = None
    evaluation_status: str | None = None
    evaluation_score: float | None = None
