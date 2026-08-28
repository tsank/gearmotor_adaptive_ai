from backend.models.evidence import EvidenceItem
from backend.services.scenarios import scenario_loader


def _scenario(run_state: dict[str, object]):
    return scenario_loader.get(str(run_state["scenario_id"]))


def get_maintenance_history(run_state: dict[str, object]) -> EvidenceItem:
    scenario = _scenario(run_state)
    available = scenario is not None and "maintenance_history" in scenario.available_evidence
    return EvidenceItem(evidence_id="maintenance-history", evidence_type="maintenance_history", source="scenario_records", status="available" if available else "missing", availability="available" if available else "unavailable", summary="Recent coupling work recorded" if available else "Maintenance history unavailable", value={"recent_work": "coupling replacement"} if available else None, reliability=0.95, relevance=0.9, supports_hypotheses=["coupling_misalignment"] if available else [])


def get_oil_analysis(run_state: dict[str, object]) -> EvidenceItem:
    scenario = _scenario(run_state)
    available = scenario is not None and "oil_analysis" in scenario.available_evidence
    return EvidenceItem(evidence_id="oil-analysis", evidence_type="oil_analysis", source="scenario_records", status="available" if available else "missing", availability="available" if available else "unavailable", summary="Wear particles and degraded lubricant" if available else "Oil analysis unavailable", value={"condition": "degraded", "wear_particles": True} if available else None, reliability=0.9, relevance=0.9, supports_hypotheses=["lubrication_degradation"] if available else [])


def get_operator_observation(run_state: dict[str, object]) -> EvidenceItem:
    return EvidenceItem(evidence_id="operator-observation", evidence_type="operator_observation", source="scenario_records", status="available", summary="Noisy operation report available", value={"abnormal_noise": True}, reliability=0.8, relevance=0.5)


def get_asset_metadata(run_state: dict[str, object]) -> EvidenceItem:
    return EvidenceItem(evidence_id="asset-metadata", evidence_type="asset_metadata", source="asset_registry", status="available", summary="Gear-motor asset metadata", value={"asset_type": "gear_motor"}, reliability=1.0, relevance=0.4)


def get_OEM_limits(run_state: dict[str, object]) -> EvidenceItem:
    return EvidenceItem(evidence_id="oem-limits", evidence_type="OEM_limits", source="oem_repository", status="available", summary="Configured operating limits", value={"temperature_max": 75, "vibration_alarm": 0.4}, reliability=0.95, relevance=0.5)


def get_historical_incidents(run_state: dict[str, object]) -> EvidenceItem:
    return EvidenceItem(evidence_id="historical-incidents", evidence_type="historical_incidents", source="incident_repository", status="available", summary="Historical incidents are weak contextual evidence", value={"similar_cases": ["bearing_failure"]}, reliability=0.55, relevance=0.3, supports_hypotheses=["bearing_degradation"])


def get_secondary_sensor(run_state: dict[str, object]) -> EvidenceItem:
    return EvidenceItem(evidence_id="secondary-sensor", evidence_type="secondary_sensor", source="sensor_2", status="available", summary="Independent sensor corroboration", value={"vibration": "normal", "agreement": False}, reliability=0.9, relevance=0.95, supports_hypotheses=["sensor_fault"], contradicts_hypotheses=["gear_tooth_damage"])

TOOLS = {name: function for name, function in {"maintenance_history": get_maintenance_history, "oil_analysis": get_oil_analysis, "operator_observation": get_operator_observation, "asset_metadata": get_asset_metadata, "OEM_limits": get_OEM_limits, "historical_incidents": get_historical_incidents, "secondary_sensor": get_secondary_sensor}.items()}
