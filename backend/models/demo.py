from pydantic import BaseModel, Field


class DemoRunRequest(BaseModel):
    scenario_id: str | None = None
    jury_scenario: str | None = Field(default=None, max_length=4000)
    demo_speed: float = Field(default=1.0, gt=0.0, le=10.0)
    enable_learning: bool = True
    failure_injections: list[str] = Field(default_factory=list)
