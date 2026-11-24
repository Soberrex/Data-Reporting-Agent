"""
tests/test_synthesizer.py
Unit tests for chart spec construction and anomaly detection triggering.

The dashboard renders whatever build_plotly_spec returns, so a spec that
silently substitutes placeholder values produces a chart that looks
plausible and is wrong. These tests pin the spec to the actual data.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.agent.nodes.synthesizer import build_plotly_spec, synthesize_report


def _state(columns, rows, goal="test question"):
    return {
        "user_goal": goal,
        "query_result": {
            "success": True,
            "columns": columns,
            "rows": rows,
            "row_count": len(rows),
            "latency_ms": 1.0,
        },
        "sanitized_sql": "SELECT 1",
        "relevant_tables": ["invoices"],
        "retry_count": 0,
        "execution_steps": [],
    }


def run_tests():
    print("Running Synthesizer Unit Tests...")

    # 1. The numeric column must be plotted even when it is not column 2.
    spec = build_plotly_spec(
        ["category", "priority", "ticket_count"],
        [["Billing", "P0", 31], ["API", "P1", 44], ["Auth", "P2", 27]],
        "tickets",
    )
    y = spec["data"][0]["y"]
    assert y == [31, 44, 27], f"must plot the real numeric column, got {y}"
    assert spec["layout"]["yaxis"]["title"] == "ticket_count", \
        f"y axis must label the plotted column, got {spec['layout']['yaxis']['title']}"

    # 2. A table with no numeric column must not invent one.
    spec = build_plotly_spec(
        ["org_name", "region"],
        [["Acme", "Europe"], ["Globex", "Asia"]],
        "orgs",
    )
    assert spec["data"] == [] or not spec["data"][0].get("y"), \
        "must not fabricate y values when no numeric column exists"

    # 3. Date-like values must produce a line chart even when the column
    #    name carries no date hint.
    spec = build_plotly_spec(
        ["period", "revenue"],
        [["2025-01-01", 10.0], ["2025-02-01", 12.0], ["2025-03-01", 11.0]],
        "revenue",
    )
    assert spec["data"][0]["type"] == "scatter", \
        f"date-like values must plot as a line, got {spec['data'][0]['type']}"

    # 4. Categorical values must produce a bar chart.
    spec = build_plotly_spec(
        ["plan_tier", "org_count"],
        [["Enterprise", 10], ["Startup", 40]],
        "tiers",
    )
    assert spec["data"][0]["type"] == "bar", \
        f"categorical values must plot as bars, got {spec['data'][0]['type']}"

    # 5. Anomaly detection must fire on date-like values regardless of the
    #    column's name.
    rows = [[f"2025-{m:02d}-01", 78.0] for m in range(1, 8)]
    rows.append(["2025-08-01", 40.8])
    rows += [[f"2025-{m:02d}-01", 78.0] for m in range(9, 13)]
    out = synthesize_report(_state(["period", "avg_margin"], rows))
    anomaly = out.get("anomaly_result")
    assert anomaly and anomaly.get("anomaly_detected"), \
        "anomaly must be detected on a date-like column not named 'date'"
    assert any("2025-08" in a["timestamp"] for a in anomaly["anomalies"]), \
        "August outlier must be the flagged point"

    # 6. The audit trail must describe what was actually checked, and must
    #    not claim the answer itself was verified.
    out = synthesize_report(_state(["plan_tier", "org_count"], [["Enterprise", 10]]))
    audit = out["audit_trail"]
    assert audit.get("guardrail_status") == "AST_VALIDATION_PASSED"
    assert "VERIFIED_SAFE" not in str(audit.get("status", "")), \
        "status must not imply the result was semantically verified"

    # 7. A failed query must not produce a chart.
    failed = _state(["a"], [])
    failed["query_result"] = None
    failed["sql_error"] = "boom"
    out = synthesize_report(failed)
    assert out["visualization_spec"] is None
    assert out["audit_trail"]["status"] == "FAILED"

    print("All 7 Synthesizer tests passed successfully!")


if __name__ == "__main__":
    run_tests()
