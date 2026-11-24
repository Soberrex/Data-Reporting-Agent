"""
tests/test_schema_retriever.py
Unit tests for the semantic schema retriever.

The retriever must put every table the question actually needs into the
prompt. When a metric lives on one table and the grouping dimension lives
on another, omitting either one causes the LLM to hallucinate a column or
invent a formula -- so these tests assert on table *closure*, not just on
a single best match.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.agent.nodes.schema_retriever import retrieve_schema_context


def _ctx(question):
    state = {"user_goal": question, "execution_steps": []}
    return retrieve_schema_context(state)


def _tables(question):
    return set(_ctx(question)["relevant_tables"])


def run_tests():
    print("Running Schema Retriever Unit Tests...")

    # 1. Revenue lives on invoices.amount; org_name lives on organizations.
    #    Both are required or the model fabricates a revenue formula.
    t = _tables("Which organizations generated the most paid revenue?")
    assert "invoices" in t, f"revenue question must include invoices, got {t}"
    assert "organizations" in t, f"per-organization question must include organizations, got {t}"

    # 2. margin_pct lives on invoices; region lives on organizations.
    t = _tables("Show the monthly average margin percentage trend for European organizations.")
    assert "invoices" in t, f"margin question must include invoices, got {t}"
    assert "organizations" in t, f"European filter needs organizations.region, got {t}"

    # 3. MRR lives on subscriptions; plan_tier lives on organizations.
    t = _tables("What is total MRR by plan tier?")
    assert "subscriptions" in t, f"MRR question must include subscriptions, got {t}"
    assert "organizations" in t, f"plan tier grouping needs organizations, got {t}"

    # 4. Single-table question must NOT drag in unrelated tables.
    t = _tables("Break down support ticket volume and average resolution hours by category and priority.")
    assert "support_tickets" in t, f"ticket question must include support_tickets, got {t}"
    assert "invoices" not in t, f"ticket question should not pull invoices, got {t}"
    assert "subscriptions" not in t, f"ticket question should not pull subscriptions, got {t}"

    # 5. Pure organizations question stays on one table.
    t = _tables("How many organizations have churned, broken down by plan tier and region?")
    assert "organizations" in t, f"churn question must include organizations, got {t}"
    assert "invoices" not in t, f"churn question should not pull invoices, got {t}"

    # 6. Whenever two tables are selected, the join path between them must
    #    appear in the prompt, or the model has to guess the join key.
    ctx = _ctx("Which organizations generated the most paid revenue?")
    assert "org_id" in ctx["schema_context"], "join path missing from schema context"
    assert "Join Paths:" in ctx["schema_context"], "Join Paths section missing"

    # 7. The amount column must actually be described in the prompt.
    assert "amount" in ctx["schema_context"], "invoices.amount missing from schema context"

    # 8. Unmatched gibberish still yields a usable default.
    t = _tables("zzzz qqqq")
    assert t, "empty match must fall back to a default table set"

    # 9. Business glossary terms must route to their owning table.
    t = _tables("What is our gross margin?")
    assert "invoices" in t, f"gross margin must route to invoices, got {t}"

    print("All 9 Schema Retriever tests passed successfully!")


if __name__ == "__main__":
    run_tests()
