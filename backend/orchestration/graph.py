from time import perf_counter

from langgraph.graph import END, START, StateGraph

from backend.orchestration.nodes import action_recommendation, closure, confidence_update, context_retrieval, critic, diagnosis_generation, evidence_planner, evidence_retrieval, evidence_sufficiency, final_critic, hypothesis_generation, intake, release_gate
from backend.orchestration.state import OrchestrationState


def route_after_sufficiency(state: OrchestrationState) -> str:
    sufficiency = state.get("evidence_sufficiency", {}).get("status")
    if state.get("iteration_count", 0) >= state.get("max_iterations", 3) and state.get("node_status", {}).get("critic") == "COMPLETED": return "closure"
    if sufficiency == "SUFFICIENT" and state.get("node_status", {}).get("critic") == "COMPLETED": return "closure"
    if sufficiency == "SUFFICIENT" or state.get("iteration_count", 0) >= state.get("max_iterations", 3): return "confidence_update"
    return "evidence_planner"


def route_after_retrieval(state: OrchestrationState) -> str:
    return "confidence_update"


def build_graph():
    graph = StateGraph(OrchestrationState)
    nodes = {
        "orchestration_intake": intake,
        "context_retrieval": context_retrieval,
        "hypothesis_generation": hypothesis_generation,
        "evidence_sufficiency": evidence_sufficiency,
        "evidence_planner": evidence_planner,
        "evidence_retrieval": evidence_retrieval,
        "confidence_update": confidence_update,
        "critic": critic,
        "closure": closure,
        "diagnosis_generation": diagnosis_generation,
        "action_recommendation": action_recommendation,
        "final_critic": final_critic,
        "release_gate": release_gate,
    }
    for name, node in nodes.items():
        def timed_node(state, node=node, name=name):
            started = perf_counter()
            update = node(state)
            timings = dict(state.get("node_timings", {}))
            timings[name] = (perf_counter() - started) * 1000.0
            return {**update, "node_timings": timings}

        graph.add_node(name, timed_node)
    graph.add_edge(START, "orchestration_intake")
    graph.add_edge("orchestration_intake", "context_retrieval")
    graph.add_edge("context_retrieval", "hypothesis_generation")
    graph.add_edge("hypothesis_generation", "evidence_sufficiency")
    graph.add_conditional_edges("evidence_sufficiency", route_after_sufficiency, {"evidence_planner": "evidence_planner", "confidence_update": "confidence_update", "closure": "closure"})
    graph.add_edge("evidence_planner", "evidence_retrieval")
    graph.add_conditional_edges("evidence_retrieval", route_after_retrieval, {"confidence_update": "confidence_update"})
    graph.add_edge("confidence_update", "critic")
    graph.add_edge("critic", "evidence_sufficiency")
    graph.add_edge("closure", "diagnosis_generation")
    graph.add_edge("diagnosis_generation", "action_recommendation")
    graph.add_edge("action_recommendation", "final_critic")
    graph.add_edge("final_critic", "release_gate")
    graph.add_edge("release_gate", END)
    return graph.compile()


orchestration_graph = build_graph()
