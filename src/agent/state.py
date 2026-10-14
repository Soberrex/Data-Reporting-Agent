"""
src/agent/state.py
TypedDict defining the LangGraph Agent State for the Autonomous Data & Reporting Agent.
"""

from typing import TypedDict, List, Dict, Any, Optional

class AgentState(TypedDict):
    # Core User Input
    user_goal: str
    
    # Semantic Routing & Schema Context
    intent: str # "direct_query", "anomaly_investigation", "what_if"
    relevant_tables: List[str]
    schema_context: str
    
    # SQL Generation & Self-Healing
    generated_sql: str
    sanitized_sql: Optional[str]
    sql_error: Optional[str]
    retry_count: int
    max_retries: int
    
    # Execution & Analytics
    query_result: Optional[Dict[str, Any]]
    anomaly_result: Optional[Dict[str, Any]]
    
    # Final Presentation & Deliverables
    visualization_spec: Optional[Dict[str, Any]] # Plotly specification
    final_summary: str
    audit_trail: Dict[str, Any]
    
    # Step-by-Step Execution Log (for SSE Streaming)
    execution_steps: List[Dict[str, Any]]
