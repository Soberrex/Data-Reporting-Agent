"""
src/agent/nodes/sql_generator.py
SQL Generator node in LangGraph.
Constructs schema-aware DuckDB SQL queries with self-correction capabilities.
"""

from src.agent.state import AgentState
from src.agent.llm_client import generate_llm_completion

SQL_SYSTEM_PROMPT = """You are a senior DuckDB SQL analytics engineer.
Your task is to write a single, highly-optimized, read-only SELECT query answering the user's business question.

Rules:
1. ONLY write SELECT statements. Never write DROP, DELETE, UPDATE, INSERT, ALTER, or PRAGMA.
2. Target DuckDB dialect (e.g. use date_trunc('month', date_col) for month truncation, ROUND(val, 2)).
3. Always qualify columns with table names or aliases when joining.
4. Output ONLY the raw SQL query. Do not wrap in markdown or include conversational text.
"""

def generate_sql(state: AgentState) -> AgentState:
    """Generates or refines SQL query based on user goal and schema context."""
    user_goal = state["user_goal"]
    schema = state["schema_context"]
    error = state.get("sql_error")
    retry_count = state.get("retry_count", 0)

    prompt_lines = [
        f"Database Schema:\n{schema}\n",
        f"User Business Question: {user_goal}"
    ]

    # Inject error context for self-healing if this is a retry attempt
    if error and retry_count > 0:
        prompt_lines.append(f"\n[SELF-HEALING CRITIC FEEDBACK]")
        prompt_lines.append(f"Your previous query was: {state.get('generated_sql')}")
        prompt_lines.append(f"It failed with error: {error}")
        prompt_lines.append(f"Please inspect the schema carefully, correct the mistake, and rewrite the query.")

    full_prompt = "\n".join(prompt_lines)
    raw_sql = generate_llm_completion(full_prompt, system_message=SQL_SYSTEM_PROMPT)

    state["generated_sql"] = raw_sql.strip()
    state["execution_steps"].append({
        "step": "sql_generated",
        "sql": state["generated_sql"],
        "retry_attempt": retry_count,
        "detail": f"Generated SQL query (attempt {retry_count + 1})"
    })
    
    return state
