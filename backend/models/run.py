from datetime import datetime, timezone
from uuid import uuid4

from pydantic import BaseModel, Field


class RunRequest(BaseModel):
    scenario_id: str


class RunState(BaseModel):
    run_id: str
    scenario_id: str
    status: str = "created"
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @classmethod
    def create(cls, scenario_id: str) -> "RunState":
        return cls(run_id=str(uuid4()), scenario_id=scenario_id)
