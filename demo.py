#!/usr/bin/env python
"""
demo.py
Interactive terminal demonstration of the Autonomous Data & Reporting Agent.

Streams the LangGraph state machine node-by-node so each stage of the
pipeline is visible as it executes: intent routing, schema injection,
SQL generation, AST guardrail enforcement, DuckDB execution, statistical
anomaly detection, and executive synthesis.

Usage:
    python demo.py                      # interactive preset menu
    python demo.py 1                    # run preset #1 directly
    python demo.py "your own question"  # ad-hoc business question
    python demo.py --all                # run every preset back to back
"""

import os
import sys
import time

# Windows consoles default to cp1252, which cannot encode the box-drawing
# and status glyphs below. Force UTF-8 so the demo runs without needing
# PYTHONIOENCODING to be set externally.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from dotenv import load_dotenv

load_dotenv()

from src.agent.graph import build_data_reporting_agent
from src.agent.state import AgentState
from src.guardrails.ast_validator import validate_sql_guardrail

# --------------------------------------------------------------------------
# Presentation helpers
# --------------------------------------------------------------------------

W = 74


def rule(char="-"):
    print(char * W)


def banner(text):
    print()
    rule("=")
    print(f" {text}")
    rule("=")


def stage(index, label, detail=""):
    print(f"\n[{index}] {label:<22}{detail}")


def indent(text, pad="      "):
    for line in str(text).rstrip().splitlines():
        print(f"{pad}{line}")


def table(columns, rows, limit=8):
    """Renders query results as a fixed-width table."""
    if not columns:
        return
    shown = rows[:limit]
    cells = [[("" if v is None else str(v)) for v in r] for r in shown]
    widths = []
    for i, col in enumerate(columns):
        longest = max([len(str(col))] + [len(c[i]) for c in cells]) if cells else len(str(col))
        widths.append(min(longest, 28))

    def fmt(vals):
        out = []
        for i, v in enumerate(vals):
            v = str(v)
            v = v if len(v) <= widths[i] else v[: widths[i] - 1] + "~"
            out.append(v.ljust(widths[i]))
        return "      " + "  ".join(out)

    print(fmt(columns))
    print("      " + "  ".join("-" * w for w in widths))
    for c in cells:
        print(fmt(c))
    if len(rows) > limit:
        print(f"      ... {len(rows) - limit} more row(s)")


# --------------------------------------------------------------------------
# Preset questions - each exercises a different path through the graph
# --------------------------------------------------------------------------

PRESETS = [
    (
        "Margin anomaly (time series -> Z-score engine fires)",
        "Show the monthly average margin percentage trend for European "
        "organizations across all months, and flag any anomalies.",
    ),
    (
        "Support ticket latency crisis",
        "Break down support ticket volume and average resolution hours by "
        "category and priority.",
    ),
    (
        "Churn breakdown",
        "How many organizations have churned, broken down by plan tier and region?",
    ),
    (
        "Top revenue accounts",
        "List the top 10 organizations ranked by total paid revenue.",
    ),
]


def initial_state(question: str) -> AgentState:
    return {
        "user_goal": question,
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
        "execution_steps": [],
    }


# --------------------------------------------------------------------------
# Core demo run
# --------------------------------------------------------------------------

def run(question: str):
    banner("AUTONOMOUS DATA & REPORTING AGENT")
    print(f" Question : {question}")
    print(f" Provider : {os.getenv('LLM_PROVIDER', 'offline')}")
    print(f" Model    : {os.getenv('LLM_MODEL', 'offline heuristic')}")
    rule()

    app = build_data_reporting_agent()
    started = time.time()

    step_no = 0
    generations = 0
    final = {}

    # stream() surfaces each node as it completes, rather than blocking
    # until the whole graph finishes the way invoke() does.
    for update in app.stream(initial_state(question), stream_mode="updates"):
        for node, state in update.items():
            if not isinstance(state, dict):
                continue
            final = state
            step_no += 1

            if node == "router":
                stage(step_no, "ROUTER", f"-> intent: {state.get('intent')}")

            elif node == "schema_retriever":
                tables = state.get("relevant_tables") or []
                stage(step_no, "SCHEMA RETRIEVER",
                      f"-> {len(tables)} table(s): {', '.join(tables)}")

            elif node == "sql_generator":
                generations += 1
                tag = "" if generations == 1 else f"  (SELF-HEAL attempt {generations})"
                stage(step_no, "SQL GENERATOR", tag)
                indent(state.get("generated_sql", "").strip())

            elif node == "critic":
                err = state.get("sql_error")
                if err:
                    stage(step_no, "CRITIC", "-> REJECTED")
                    indent(f"error: {err}")
                    retries = state.get("retry_count", 0)
                    budget = state.get("max_retries", 2)
                    if retries < budget:
                        indent(f"feeding error back to generator (retry {retries}/{budget})")
                    else:
                        indent("retry budget exhausted")
                else:
                    q = state.get("query_result") or {}
                    stage(step_no, "AST GUARDRAIL", "-> PASS (read-only SELECT)")
                    sanitized = (state.get("sanitized_sql") or "").upper()
                    original = (state.get("generated_sql") or "").upper()
                    if "LIMIT" in sanitized and "LIMIT" not in original:
                        indent("LIMIT 1000 auto-injected (DoS protection)")
                    stage(step_no, "DUCKDB EXECUTION",
                          f"-> {q.get('row_count', 0)} rows in {q.get('latency_ms', 0)}ms")
                    table(q.get("columns") or [], q.get("rows") or [])

            elif node == "synthesizer":
                anomaly = state.get("anomaly_result")
                if anomaly and anomaly.get("anomaly_detected"):
                    stage(step_no, "ANOMALY ENGINE",
                          f"-> {anomaly.get('count')} FLAGGED "
                          f"(baseline mean {anomaly.get('baseline_mean')})")
                    for a in anomaly.get("anomalies", []):
                        indent(f"{a['timestamp']}: {a['observed_value']} "
                               f"({a['type']}, {a['deviation_pct']}% vs baseline)")
                else:
                    stage(step_no, "ANOMALY ENGINE",
                          "-> none flagged (needs >=4 rows of time series)")
                spec = state.get("visualization_spec")
                if spec:
                    stage(step_no, "PLOTLY SPEC",
                          f"-> {spec.get('type', 'chart')} ready for dashboard")

    banner("EXECUTIVE BRIEFING")
    print(final.get("final_summary", "(no summary produced)"))
    rule()
    print(f" Total wall time : {time.time() - started:.1f}s")
    healed = "no self-healing needed" if generations <= 1 else "self-healing engaged"
    print(f" SQL generations : {generations} ({healed})")
    audit = final.get("audit_trail") or {}
    if audit:
        print(f" Audit status    : {audit.get('status', 'n/a')}")
    rule()


# --------------------------------------------------------------------------
# Security demonstration
# --------------------------------------------------------------------------

ATTACKS = [
    "DROP TABLE invoices",
    "DELETE FROM organizations WHERE 1=1",
    "UPDATE invoices SET amount = 0",
    "SELECT * FROM invoices; DROP TABLE users",
    "PRAGMA database_list",
]


def security_demo():
    banner("DETERMINISTIC GUARDRAIL DEMONSTRATION")
    print(" Malicious SQL is rejected by sqlglot AST analysis -- outside the LLM,")
    print(" so no amount of prompt injection can talk its way past it.\n")
    for sql in ATTACKS:
        verdict = validate_sql_guardrail(sql)
        if verdict.get("valid"):
            print(f"  [ALLOWED] {sql}")
        else:
            print(f"  [BLOCKED] {sql}")
            print(f"            {verdict.get('error_type')}: {verdict.get('message')}")
    rule()


# --------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------

def menu() -> str:
    banner("SELECT A DEMONSTRATION QUERY")
    for i, (label, _) in enumerate(PRESETS, 1):
        print(f"  {i}. {label}")
    print(f"  {len(PRESETS) + 1}. Run all presets")
    print()
    choice = input(" Choice [1]: ").strip() or "1"
    if choice == str(len(PRESETS) + 1):
        return "--all"
    if choice.isdigit() and 1 <= int(choice) <= len(PRESETS):
        return PRESETS[int(choice) - 1][1]
    return choice


def main():
    arg = " ".join(sys.argv[1:]).strip()

    if not arg:
        arg = menu()

    if arg == "--all":
        for _, question in PRESETS:
            run(question)
    elif arg.isdigit() and 1 <= int(arg) <= len(PRESETS):
        run(PRESETS[int(arg) - 1][1])
    else:
        run(arg)

    security_demo()
    print("\nDemo complete.\n")


if __name__ == "__main__":
    main()
