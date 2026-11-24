"""
src/agent/nodes/synthesizer.py
Executive Synthesizer node in LangGraph.
Runs statistical anomaly detection, builds interactive Plotly chart specs, and drafts executive summaries.
"""

from typing import Dict, Any, List
from src.agent.state import AgentState
from src.tools.anomaly_tools import detect_zscore_anomalies

DATE_HINTS = ("date", "month", "time", "day", "week", "quarter", "year", "period")


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _numeric_column(columns, rows):
    """
    Index of the first column whose values are numeric.

    Position is not reliable: a result such as (category, priority, count)
    puts the metric third. Picking column 1 blindly and substituting a
    placeholder when it is not numeric renders a chart that looks valid
    and shows nothing real, so the column is located by inspecting values.
    """
    for idx in range(len(columns)):
        vals = [r[idx] for r in rows if idx < len(r) and r[idx] is not None]
        if vals and all(_is_number(v) for v in vals):
            return idx
    return None


def _looks_like_date(value) -> bool:
    text = str(value)
    if len(text) < 6:
        return False
    head = text[:10]
    return head.count("-") >= 2 or head.count("/") >= 2


def _temporal_column(columns, rows):
    """
    Index of the column holding timestamps.

    Checked by value first so a column named 'period' or 'bucket' is still
    recognised, falling back to the column name for empty result sets.
    """
    for idx in range(len(columns)):
        vals = [r[idx] for r in rows if idx < len(r) and r[idx] is not None]
        if vals and all(_looks_like_date(v) for v in vals):
            return idx
    for idx, col in enumerate(columns):
        if any(h in str(col).lower() for h in DATE_HINTS):
            return idx
    return None



def synthesize_report(state: AgentState) -> AgentState:
    """
    Synthesizes the final output, runs anomaly checks on results, and creates a Plotly spec.
    """
    q_result = state.get("query_result")
    
    # 1. Handle error cases if retries were exhausted
    if not q_result or not q_result.get("success"):
        error_msg = state.get("sql_error", "Unknown execution error")
        state["final_summary"] = f"Unable to complete query after {state.get('retry_count', 0)} attempts. Reason: {error_msg}"
        state["visualization_spec"] = None
        state["audit_trail"] = {
            "status": "FAILED",
            "error": error_msg,
            "retries": state.get("retry_count", 0)
        }
        return state

    columns = q_result.get("columns", [])
    rows = q_result.get("rows", [])
    row_count = q_result.get("row_count", 0)
    
    # 2. Check for time-series anomalies if applicable
    anomaly_summary = None
    time_idx = _temporal_column(columns, rows)
    val_idx = _numeric_column(columns, rows)
    if row_count >= 4 and time_idx is not None and val_idx is not None and time_idx != val_idx:
        time_col_name = columns[time_idx]
        val_col_name = columns[val_idx]
        data_records = [
            {time_col_name: r[time_idx], val_col_name: r[val_idx]}
            for r in rows
            if r[val_idx] is not None
        ]
        anomaly_res = detect_zscore_anomalies(
            data_records, value_col=val_col_name, time_col=time_col_name
        )
        if anomaly_res["anomaly_detected"]:
            state["anomaly_result"] = anomaly_res
            anomaly_summary = (
                f"Detected {anomaly_res['count']} statistical anomaly "
                f"(Z-Score > 2.5). Baseline mean: {anomaly_res['baseline_mean']}."
            )

    # 3. Build Plotly Chart Specification
    chart_spec = build_plotly_spec(columns, rows, state["user_goal"])
    state["visualization_spec"] = chart_spec

    # 4. Generate Human Executive Summary
    summary_lines = []
    summary_lines.append(f"**Query Results Summary** ({row_count} rows retrieved in {q_result.get('latency_ms', 0)}ms):")
    
    if anomaly_summary:
        summary_lines.append(f"\n🚨 **Statistical Anomaly Alert:** {anomaly_summary}")
        for anom in state["anomaly_result"].get("anomalies", []):
            summary_lines.append(f"- **{anom['timestamp']}**: Observed {anom['observed_value']} ({anom['type']} of {abs(anom['deviation_pct'])}% vs baseline).")
            
    summary_lines.append(f"\n**Top Findings:**")
    for idx, r in enumerate(rows[:5]):
        row_str = " | ".join([f"{col}: {val}" for col, val in zip(columns, r)])
        summary_lines.append(f"{idx + 1}. {row_str}")
        
    if row_count > 5:
        summary_lines.append(f"*(and {row_count - 5} more records...)*")

    state["final_summary"] = "\n".join(summary_lines)

    # 5. Populate Audit Trail (For FDE & Engineering verification)
    state["audit_trail"] = {
        "status": "COMPLETED",
        "sql_query": state.get("sanitized_sql"),
        "execution_latency_ms": q_result.get("latency_ms"),
        "rows_scanned": row_count,
        "guardrail_status": "AST_VALIDATION_PASSED",
        "retry_count": state.get("retry_count", 0),
        "tables_used": state.get("relevant_tables", []),
        # The guardrail proves the query was read-only and bounded. It does
        # not check that the SQL answers the question asked, so the result
        # is explicitly not claimed to be semantically verified.
        "result_verification": "NOT_VALIDATED"
    }

    state["execution_steps"].append({
        "step": "synthesis_complete",
        "detail": "Generated executive briefing, Plotly visualization spec, and audit trail."
    })

    return state

def build_plotly_spec(columns: List[str], rows: List[List[Any]], query_title: str) -> Dict[str, Any]:
    """Generates an interactive Plotly specification for the frontend."""
    if not columns or not rows:
        return {"data": [], "layout": {"title": query_title}}

    val_idx = _numeric_column(columns, rows)
    if val_idx is None:
        # Nothing numeric to plot. Returning an empty series keeps the
        # frontend honest rather than drawing a flat placeholder line.
        return {
            "data": [],
            "layout": {"title": {"text": query_title[:60]},
                       "annotations": [{"text": "No numeric column to plot",
                                        "showarrow": False}]},
        }

    time_idx = _temporal_column(columns, rows)
    label_idx = time_idx if time_idx is not None and time_idx != val_idx else None
    if label_idx is None:
        label_idx = next((i for i in range(len(columns)) if i != val_idx), 0)

    x_vals = [r[label_idx] for r in rows]
    y_vals = [r[val_idx] for r in rows]
    is_time_series = time_idx is not None and time_idx == label_idx

    trace_type = "scatter" if is_time_series else "bar"
    trace = {
        "x": x_vals,
        "y": y_vals,
        "type": trace_type,
        "name": columns[val_idx],
        "marker": {"color": "#6366F1"}
    }

    if is_time_series:
        trace["mode"] = "lines+markers"
        trace["line"] = {"color": "#6366F1", "width": 3}

    layout = {
        "title": {"text": query_title[:60], "font": {"color": "#F3F4F6", "size": 16}},
        "paper_bgcolor": "#111827",
        "plot_bgcolor": "#1F2937",
        "font": {"color": "#9CA3AF", "family": "Inter, sans-serif"},
        "xaxis": {"gridcolor": "#374151", "title": columns[label_idx]},
        "yaxis": {"gridcolor": "#374151", "title": columns[val_idx]},
        "margin": {"l": 50, "r": 30, "t": 50, "b": 50}
    }

    return {"data": [trace], "layout": layout}
