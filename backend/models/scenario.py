from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field


class JuryScenarioInput(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class StructuredScenario(BaseModel):
    asset_type: str = "gear_motor"
    symptoms: list[str] = Field(default_factory=list)
    recent_events: list[str] = Field(default_factory=list)
    conditions: dict[str, str] = Field(default_factory=dict)
    missing_data: list[str] = Field(default_factory=list)
    known_fault_type: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @classmethod
    def from_text(cls, text: str) -> "StructuredScenario":
        lowered = text.lower()
        symptoms = [
            symptom
            for keyword, symptom in (
                ("vibration", "intermittent_vibration"),
                ("temperature", "temperature_change"),
                ("noise", "abnormal_noise"),
            )
            if keyword in lowered
        ]
        recent_events = ["maintenance"] if "maintenance" in lowered else []
        missing_data = [
            data
            for keyword, data in (("oil", "oil_analysis"), ("history", "maintenance_history"))
            if "missing" in lowered and keyword in lowered
        ]
        conditions = {
            condition: value
            for condition, value, keyword in (
                ("temperature", "normal", "normal"),
                ("motor_current", "slightly_high", "current"),
            )
            if keyword in lowered
        }
        signal_profile = None
        if "bearing" in lowered or "bearing housing" in lowered:
            signal_profile = "bearing_failure"
        elif any(keyword in lowered for keyword in ("sensor fault", "accelerometer", "vibration sensor")):
            signal_profile = "accelerometer_fault"
        elif any(keyword in lowered for keyword in ("lubrication degradation", "lubricant condition", "oil condition", "grease condition")):
            signal_profile = "lubrication_degradation"
        elif any(keyword in lowered for keyword in ("coupling", "alignment", "shaft", "maintenance")) and "vibration" in lowered:
            signal_profile = "post_maintenance_misalignment"
        elif any(keyword in lowered for keyword in ("gearbox", "gear tooth", "metallic noise", "high vibration", "strong vibration", "severe vibration")):
            signal_profile = "incipient_gear_tooth_damage"
        return cls(symptoms=symptoms, recent_events=recent_events, conditions=conditions, missing_data=missing_data, metadata={"signal_profile": signal_profile, "source_text": lowered} if signal_profile else {"source_text": lowered})


class ScenarioDefinition(BaseModel):
    scenario_id: str
    title: str
    description: str
    asset_type: str = "gear_motor"
    observable_symptoms: list[str]
    available_evidence: list[str]
    missing_evidence: list[str]
    hidden_ground_truth: str
    expected_useful_evidence: list[str]
    minimum_sufficient_evidence: list[str]
    expected_behavior: str
    target_failure_type: str
    target_learning_layer: str
    random_seed: int
    metadata: dict[str, Any] = Field(default_factory=dict)

    def to_structured(self) -> StructuredScenario:
        return StructuredScenario(
            asset_type=self.asset_type,
            symptoms=self.observable_symptoms,
            missing_data=self.missing_evidence,
            known_fault_type=None,
        )
