"""
src/agent/graph.py
Compiles the LangGraph State Machine for the Autonomous Data Reporting Agent.
Implements the router -> schema -> generate -> critic -> retry/synthesize loop.
"""

from langgraph.graph import StateGraph, START, END

from src.agent.state import AgentState
from src.agent.nodes.router import route_intent
from src.agent.nodes.schema_retriever import retrieve_schema_context
from src.agent.nodes.sql_generator import generate_sql
from src.agent.nodes.critic import evaluate_and_execute, should_retry_sql
from src.agent.nodes.synthesizer import synthesize_report

def build_data_reporting_agent():
    """
    Constructs and compiles the LangGraph State Machine.
    """
    workflow = StateGraph(AgentState)

    # 1. Register Nodes
    workflow.add_node("router", route_intent)
    workflow.add_node("schema_retriever", retrieve_schema_context)
    workflow.add_node("sql_generator", generate_sql)
    workflow.add_node("critic", evaluate_and_execute)
    workflow.add_node("synthesizer", synthesize_report)

    # 2. Add Fixed Edges
    workflow.add_edge(START, "router")
    workflow.add_edge("router", "schema_retriever")
    workflow.add_edge("schema_retriever", "sql_generator")
    workflow.add_edge("sql_generator", "critic")

    # 3. Add Conditional Self-Healing Retry Loop
    workflow.add_conditional_edges(
        "critic",
        should_retry_sql,
        {
            "retry_generation": "sql_generator", # Loop back to self-correct
            "proceed_to_analytics": "synthesizer" # Forward to final report
        }
    )

    # 4. Final Exit Edge
    workflow.add_edge("synthesizer", END)

    # Compile the graph
    app = workflow.compile()
    return app

def run_agent_query(user_query: str) -> AgentState:
    """
    Helper function to run an end-to-end query through the compiled LangGraph agent.
    """
    app = build_data_reporting_agent()
    
    initial_state: AgentState = {
        "user_goal": user_query,
        "intent": "direct_query",
        "relevant_tables": [],
        "schema_context": "",
        "generated_sql": "",
        "sanitized_sql": None,
        "sql_error": None,
        "retry_count": 0,
        "max_retries": 2,
        "query_result": None,
        "anomaly_result": None,
        "visualization_spec": None,
        "final_summary": "",
        "audit_trail": {},
        "execution_steps": []
    }

    final_state = app.invoke(initial_state)
    return final_state
