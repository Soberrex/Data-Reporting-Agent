"""
src/agent/nodes/critic.py
Critic and Execution node in LangGraph.
Enforces AST guardrails, executes queries against DuckDB, and manages the self-healing retry loop.
"""

from src.agent.state import AgentState
from src.tools.db_tools import execute_safe_query

def evaluate_and_execute(state: AgentState) -> AgentState:
    """
    Executes the generated SQL with AST guardrails.
    If an error occurs, records the error for self-healing.
    """
    sql = state["generated_sql"]
    
    result = execute_safe_query(sql)
    
    if result["success"]:
        state["query_result"] = result
        state["sanitized_sql"] = result["sanitized_sql"]
        state["sql_error"] = None
        state["execution_steps"].append({
            "step": "query_executed",
            "success": True,
            "row_count": result["row_count"],
            "latency_ms": result["latency_ms"],
            "detail": f"Successfully executed query ({result['row_count']} rows in {result['latency_ms']}ms)"
        })
    else:
        state["query_result"] = None
        state["sql_error"] = result["error"]
        state["retry_count"] = state.get("retry_count", 0) + 1
        state["execution_steps"].append({
            "step": "query_failed",
            "success": False,
            "error": result["error"],
            "retry_count": state["retry_count"],
            "detail": f"Critic caught error: {result['error']}"
        })

    return state

def should_retry_sql(state: AgentState) -> str:
    """
    Conditional edge function in LangGraph.
    Determines whether to retry SQL generation or proceed to analytics/synthesis.
    """
    if state.get("sql_error") and state.get("retry_count", 0) < state.get("max_retries", 2):
        return "retry_generation"
    return "proceed_to_analytics"
