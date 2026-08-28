import json
import hashlib
from pathlib import Path

from backend.models.scenario import ScenarioDefinition, StructuredScenario


class ScenarioLoader:
    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self._scenarios = self._load_all()

    def _load_all(self) -> dict[str, ScenarioDefinition]:
        scenarios: dict[str, ScenarioDefinition] = {}
        for path in sorted(self.directory.glob("*.json")):
            scenario = ScenarioDefinition.model_validate_json(path.read_text())
            scenarios[scenario.scenario_id] = scenario
        return scenarios

    def list(self) -> list[ScenarioDefinition]:
        return list(self._scenarios.values())

    def get(self, scenario_id: str) -> ScenarioDefinition | None:
        return self._scenarios.get(scenario_id)

    def register(self, scenario: ScenarioDefinition) -> None:
        self._scenarios[scenario.scenario_id] = scenario

    def generate(self, structured: StructuredScenario) -> ScenarioDefinition:
        fingerprint = hashlib.sha256(json.dumps(structured.model_dump(), sort_keys=True).encode()).hexdigest()
        seed = int(fingerprint[:8], 16)
        return ScenarioDefinition(
            scenario_id=f"NEW-{fingerprint[:10].upper()}",
            title="Generated new scenario",
            description="Deterministic placeholder generated from interpreted jury input.",
            observable_symptoms=structured.symptoms,
            available_evidence=list(structured.conditions),
            missing_evidence=structured.missing_data,
            hidden_ground_truth="unresolved",
            expected_useful_evidence=list(structured.conditions),
            minimum_sufficient_evidence=[],
            expected_behavior="Preserve uncertainty and request discriminative evidence.",
            target_failure_type="novel_or_unresolved",
            target_learning_layer="L1",
            random_seed=seed,
            metadata={"conditions": structured.conditions, **structured.metadata},
        )


scenario_loader = ScenarioLoader(Path(__file__).resolve().parents[2] / "scenarios")
