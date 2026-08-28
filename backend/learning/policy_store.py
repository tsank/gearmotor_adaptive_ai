import json
from pathlib import Path

from backend.models.learning import PolicyVersion
from backend.storage.repositories.documents import PolicyRepository


class PolicyStore:
    def __init__(self, directory: Path | None = None) -> None:
        self.directory = directory or Path(__file__).resolve().parents[2] / "policies"
        self.workflow_path = self.directory / "workflow_policy.json"
        self.history_path = self.directory / "policy_history.json"
        self.repository = PolicyRepository()
        if not self.repository.list():
            current = self.current()
            self.repository.save(current.version, current.model_dump(mode="json"), "ACTIVE", None)

    def current(self) -> PolicyVersion:
        return PolicyVersion.model_validate_json(self.workflow_path.read_text())

    def history(self) -> list[PolicyVersion]:
        return [PolicyVersion.model_validate(item) for item in json.loads(self.history_path.read_text())]

    def apply(self, proposal: dict[str, object], reason: str) -> PolicyVersion:
        current = self.current()
        next_version = f"v{len(self.history()) + 1}"
        workflows = dict(current.workflows)
        workflows.update({key: value for key, value in proposal.get("proposed_policy", {}).get("workflows", {}).items()})
        updated = PolicyVersion(version=next_version, workflows=workflows, calibration=current.calibration, change_reason=reason)
        self.workflow_path.write_text(updated.model_dump_json())
        history = [item.model_dump(mode="json") for item in self.history()] + [updated.model_dump(mode="json")]
        self.history_path.write_text(json.dumps(history, indent=2))
        self.repository.save(updated.version, updated.model_dump(mode="json"), "ACTIVE", current.version)
        return updated

    def rollback(self, version: str) -> PolicyVersion:
        selected = next((item for item in self.history() if item.version == version), None)
        if selected is None: raise KeyError(version)
        self.workflow_path.write_text(selected.model_dump_json())
        self.repository.save(selected.version, selected.model_dump(mode="json"), "ACTIVE", None)
        return selected


policy_store = PolicyStore()
