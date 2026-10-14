"""
src/agent/nodes/schema_retriever.py
Schema Context Retriever node in LangGraph.
Selects only the relevant tables and join paths needed for the user's specific query.
"""

from src.agent.state import AgentState
from src.tools.db_tools import get_schema_catalog

def retrieve_schema_context(state: AgentState) -> AgentState:
    """
    Selects relevant tables from schema_catalog.json and injects business definitions.
    """
    catalog = get_schema_catalog()
    query = state["user_goal"].lower()
    
    table_scores = {}
    for table in catalog["tables"]:
        tname = table["table_name"]
        score = 0
        
        # Check table name mention
        if tname in query or tname.rstrip("s") in query:
            score += 5
            
        # Check table description
        for word in table["description"].lower().split():
            if len(word) > 3 and word in query:
                score += 2
                
        # Check column names
        for col in table["columns"]:
            cname = col["name"].lower()
            if cname in query:
                score += 3
            if col["description"].lower() in query:
                score += 1
                
        table_scores[tname] = score

    # Select tables with positive score, or default to top 2 if general query
    matched_tables = [t for t, s in table_scores.items() if s > 0]
    if not matched_tables:
        matched_tables = ["organizations", "invoices"] # Sensible default for high-level questions

    # Always include organizations if joining
    if len(matched_tables) > 1 and "organizations" not in matched_tables:
        matched_tables.append("organizations")

    state["relevant_tables"] = matched_tables

    # Build schema prompt snippet
    schema_lines = []
    schema_lines.append(f"Target Database: {catalog['database_name']} (DuckDB dialect)")
    schema_lines.append("\nRelevant Tables:")
    
    for table in catalog["tables"]:
        if table["table_name"] in matched_tables:
            schema_lines.append(f"\nTable: {table['table_name']} ({table['description']})")
            schema_lines.append("Columns:")
            for col in table["columns"]:
                schema_lines.append(f"  - {col['name']} ({col['type']}): {col['description']}")

    schema_lines.append("\nJoin Paths:")
    for path in catalog["join_paths"]:
        parts = path.split(" = ")
        t1 = parts[0].split(".")[0]
        t2 = parts[1].split(".")[0]
        if t1 in matched_tables and t2 in matched_tables:
            schema_lines.append(f"  - {path}")

    schema_lines.append("\nBusiness Definitions:")
    for term, definition in catalog["business_glossary"].items():
        if term.lower() in query:
            schema_lines.append(f"  - {term}: {definition}")

    state["schema_context"] = "\n".join(schema_lines)
    state["execution_steps"].append({
        "step": "schema_retrieved",
        "relevant_tables": matched_tables,
        "detail": f"Matched tables: {', '.join(matched_tables)}"
    })
    
    return state
