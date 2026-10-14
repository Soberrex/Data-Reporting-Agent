"""
src/agent/nodes/router.py
Intent classification node in the LangGraph agent.
Routes requests to direct SQL aggregation, anomaly root-cause analysis, or scenario simulation.
"""

from src.agent.state import AgentState

ANOMALY_KEYWORDS = ["anomaly", "outlier", "drop", "spike", "dip", "surge", "why did", "unusual", "deviat", "abnormal"]
WHAT_IF_KEYWORDS = ["what if", "simulate", "scenario", "forecast", "projection", "predict if", "if we increase", "if we decrease"]

def route_intent(state: AgentState) -> AgentState:
    """Classifies user intent based on query semantics."""
    query = state["user_goal"].lower()
    
    if any(k in query for k in WHAT_IF_KEYWORDS):
        intent = "what_if"
    elif any(k in query for k in ANOMALY_KEYWORDS):
        intent = "anomaly_investigation"
    else:
        intent = "direct_query"
        
    state["intent"] = intent
    state["execution_steps"].append({
        "step": "intent_routed",
        "intent": intent,
        "detail": f"Classified intent as '{intent}'"
    })
    return state
