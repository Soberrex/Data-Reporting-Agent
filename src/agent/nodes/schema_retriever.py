"""
src/agent/nodes/schema_retriever.py
Schema Context Retriever node in LangGraph.
Selects the relevant tables and join paths needed for the user's specific query.

Selection is deliberately *closed over the join graph*: business questions
routinely put the metric on one table (invoices.amount) and the grouping
dimension on another (organizations.region). Supplying only the single
best-matching table is what causes an LLM to invent a column or fabricate
a formula, so the retriever resolves the full set of tables required to
answer the question and includes the join paths that connect them.
"""

from typing import Dict, List, Set

from src.agent.state import AgentState
from src.tools.db_tools import get_schema_catalog

# Business vocabulary -> the table that physically owns that concept.
# Keeps the model from reaching for a metric on a table that lacks it.
CONCEPT_SYNONYMS: Dict[str, List[str]] = {
    "invoices": [
        "revenue", "sales", "paid", "payment", "billing", "billed", "invoice",
        "amount", "margin", "gross margin", "margin percentage", "profit",
        "profitability", "collected", "outstanding", "overdue", "failed payment",
    ],
    "subscriptions": [
        "mrr", "arr", "recurring revenue", "subscription", "subscribed",
        "billing cycle", "contract", "renewal", "canceled", "cancelled",
    ],
    "support_tickets": [
        "ticket", "support", "resolution", "resolve", "sla", "latency",
        "escalation", "priority", "p0", "p1", "critical ticket", "backlog",
    ],
    "users": [
        "user", "seat", "login", "account holder", "headcount", "employee",
        "role", "admin", "active user",
    ],
    "organizations": [
        "organization", "org", "customer", "client", "account", "company",
        "churn", "churned", "retention", "plan tier", "tier", "region",
        "industry", "segment", "geography", "territory",
    ],
}

# Attributes that only exist on the hub table. If a question groups or
# filters by one of these while measuring something else, the hub must be
# joined in or the dimension is unavailable.
HUB_DIMENSIONS = [
    "region", "plan tier", "tier", "industry", "segment", "geography",
    "customer", "client", "account", "company", "organization", "org name",
    "by org", "per org", "europe", "america", "asia", "emea", "apac",
    "enterprise", "mid-market", "startup",
]

MAX_TABLES = 3


def _hub_table(catalog) -> str:
    """The table most join paths route through (the star-schema centre)."""
    counts: Dict[str, int] = {}
    for path in catalog.get("join_paths", []):
        for side in path.split(" = "):
            t = side.split(".")[0].strip()
            counts[t] = counts.get(t, 0) + 1
    if not counts:
        return "organizations"
    return max(counts, key=counts.get)


def _glossary_tables(catalog, query: str) -> Set[str]:
    """
    Maps a mentioned business-glossary term onto the tables whose columns its
    definition refers to, so 'gross margin' reaches invoices even when the
    user never says 'invoice'.
    """
    hits: Set[str] = set()
    for term, definition in catalog.get("business_glossary", {}).items():
        if term.lower() not in query:
            continue
        text = f"{term} {definition}".lower()
        for table in catalog["tables"]:
            tname = table["table_name"]
            if tname in text or tname.rstrip("s") in text:
                hits.add(tname)
            for col in table["columns"]:
                cname = col["name"].lower()
                # Ignore join keys: they appear on every table and carry no signal.
                if cname.endswith("_id"):
                    continue
                if cname in text:
                    hits.add(tname)
    return hits


def _score_tables(catalog, query: str) -> Dict[str, int]:
    scores: Dict[str, int] = {}
    for table in catalog["tables"]:
        tname = table["table_name"]
        score = 0

        if tname in query or tname.rstrip("s") in query:
            score += 5

        for phrase in CONCEPT_SYNONYMS.get(tname, []):
            if phrase in query:
                score += 4

        for col in table["columns"]:
            cname = col["name"].lower()
            if cname.endswith("_id"):
                continue
            if cname in query:
                score += 3
            # Match on a descriptive column name split into words
            # (e.g. "resolution_hrs" -> "resolution").
            head = cname.split("_")[0]
            if len(head) > 3 and head in query:
                score += 2

        desc_words = {w for w in table["description"].lower().split() if len(w) > 4}
        score += sum(1 for w in desc_words if w in query)

        scores[tname] = score
    return scores


def _select_tables(catalog, query: str) -> List[str]:
    scores = _score_tables(catalog, query)
    hub = _hub_table(catalog)

    selected: Set[str] = {t for t, s in scores.items() if s > 0}
    selected |= _glossary_tables(catalog, query)

    # Sensible default for vague high-level questions.
    if not selected:
        return [hub, "invoices"] if "invoices" in scores else [hub]

    # Trim to the strongest signals before closing the join graph, so prompt
    # size stays bounded on questions that brush against many tables.
    if len(selected) > MAX_TABLES:
        selected = set(sorted(selected, key=lambda t: scores.get(t, 0), reverse=True)[:MAX_TABLES])

    # Join-graph closure: in this star schema every spoke joins through the
    # hub, so any multi-table answer needs the hub present.
    if len(selected) > 1 and hub not in selected:
        selected.add(hub)

    # A metric on a spoke table that is grouped or filtered by a hub-only
    # attribute also needs the hub.
    if hub not in selected and any(dim in query for dim in HUB_DIMENSIONS):
        selected.add(hub)

    # Order deterministically, following catalog order for stable prompts.
    order = [t["table_name"] for t in catalog["tables"]]
    return [t for t in order if t in selected]


def retrieve_schema_context(state: AgentState) -> AgentState:
    """
    Selects relevant tables from schema_catalog.json and injects business definitions.
    """
    catalog = get_schema_catalog()
    query = state["user_goal"].lower()

    matched_tables = _select_tables(catalog, query)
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
    join_lines = []
    for path in catalog["join_paths"]:
        parts = path.split(" = ")
        t1 = parts[0].split(".")[0]
        t2 = parts[1].split(".")[0]
        if t1 in matched_tables and t2 in matched_tables:
            join_lines.append(f"  - {path}")
    if join_lines:
        schema_lines.extend(join_lines)
    else:
        schema_lines.append("  - (single table query, no joins required)")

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
