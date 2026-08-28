from typing import Literal

from pydantic import BaseModel, Field


class EvidenceItem(BaseModel):
    evidence_id: str
    evidence_type: str = "unknown"
    source: str = "unknown"
    timestamp: str | None = None
    summary: str | None = None
    status: Literal["available", "missing", "partial", "unreliable", "stale"] = "available"
    value: dict[str, object] | str | None = None
    reliability: float = Field(default=1.0, ge=0.0, le=1.0)
    recency: float = Field(default=1.0, ge=0.0, le=1.0)
    availability: str = "available"
    cost: float = Field(default=1.0, ge=0.0)
    latency: float = Field(default=0.1, ge=0.0)
    relevance: float = Field(default=0.5, ge=0.0, le=1.0)
    supports_hypotheses: list[str] = Field(default_factory=list)
    contradicts_hypotheses: list[str] = Field(default_factory=list)
