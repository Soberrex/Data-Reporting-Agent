"""
src/agent/nodes/synthesizer.py
Executive Synthesizer node in LangGraph.
Runs statistical anomaly detection, builds interactive Plotly chart specs, and drafts executive summaries.
"""

from typing import Dict, Any, List
from src.agent.state import AgentState
from src.tools.anomaly_tools import detect_zscore_anomalies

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
    if row_count >= 4 and len(columns) >= 2:
        # Check if first column looks like a date/month and second is a number
        first_col_name = columns[0].lower()
        if "date" in first_col_name or "month" in first_col_name or "time" in first_col_name:
            val_col_name = columns[1]
            data_records = [{columns[0]: r[0], val_col_name: r[1]} for r in rows if r[1] is not None]
            anomaly_res = detect_zscore_anomalies(data_records, value_col=val_col_name, time_col=columns[0])
            if anomaly_res["anomaly_detected"]:
                state["anomaly_result"] = anomaly_res
                anomaly_summary = f"Detected {anomaly_res['count']} statistical anomaly (Z-Score > 2.5). Baseline mean: {anomaly_res['baseline_mean']}."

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
        "status": "VERIFIED_SAFE",
        "sql_query": state.get("sanitized_sql"),
        "execution_latency_ms": q_result.get("latency_ms"),
        "rows_scanned": row_count,
        "guardrail_status": "AST_VALIDATION_PASSED",
        "retry_count": state.get("retry_count", 0),
        "tables_used": state.get("relevant_tables", [])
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

    # Determine chart type: time series -> line, categories -> bar
    x_vals = [r[0] for r in rows]
    y_vals = [r[1] if len(r) > 1 and isinstance(r[1], (int, float)) else 1 for r in rows]
    
    first_col = columns[0].lower()
    is_time_series = "date" in first_col or "month" in first_col or "time" in first_col

    trace_type = "scatter" if is_time_series else "bar"
    trace = {
        "x": x_vals,
        "y": y_vals,
        "type": trace_type,
        "name": columns[1] if len(columns) > 1 else columns[0],
        "marker": {"color": "#6366F1"} # Electric Indigo
    }
    
    if is_time_series:
        trace["mode"] = "lines+markers"
        trace["line"] = {"color": "#6366F1", "width": 3}

    layout = {
        "title": {"text": query_title[:60], "font": {"color": "#F3F4F6", "size": 16}},
        "paper_bgcolor": "#111827",
        "plot_bgcolor": "#1F2937",
        "font": {"color": "#9CA3AF", "family": "Inter, sans-serif"},
        "xaxis": {"gridcolor": "#374151", "title": columns[0]},
        "yaxis": {"gridcolor": "#374151", "title": columns[1] if len(columns) > 1 else "Value"},
        "margin": {"l": 50, "r": 30, "t": 50, "b": 50}
    }

    return {"data": [trace], "layout": layout}
