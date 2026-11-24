"""
src/api/main.py
FastAPI service exposing the reporting agent over HTTP.

The graph is compiled once at startup and streamed per request, so each
node completion is pushed to the browser as a Server-Sent Event rather
than the client waiting for the whole pipeline to finish.
"""

import asyncio
import json
import os
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

load_dotenv()

from src.agent.graph import build_data_reporting_agent
from src.guardrails.ast_validator import validate_sql_guardrail

STATIC_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "static")

PRESETS = [
    {
        "label": "Margin anomaly",
        "question": "Show the monthly average margin percentage trend for European "
                    "organizations across all months, and flag any anomalies.",
    },
    {
        "label": "Ticket latency",
        "question": "Break down support ticket volume and average resolution hours "
                    "by category and priority.",
    },
    {
        "label": "Churn breakdown",
        "question": "How many organizations have churned, broken down by plan tier and region?",
    },
    {
        "label": "Top revenue",
        "question": "List the top 10 organizations ranked by total paid revenue.",
    },
]

NODE_LABELS = {
    "router": "Intent router",
    "schema_retriever": "Schema retriever",
    "sql_generator": "SQL generator",
    "critic": "Guardrail + execution",
    "synthesizer": "Anomaly + synthesis",
}

app = FastAPI(title="Autonomous Data & Reporting Agent")

_graph = None


@app.on_event("startup")
def _compile_graph():
    # Compiling once avoids rebuilding the state machine on every request.
    global _graph
    _graph = build_data_reporting_agent()


class QueryRequest(BaseModel):
    question: str


class ValidateRequest(BaseModel):
    sql: str


def _initial_state(question: str) -> Dict[str, Any]:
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


def _sse(event: str, payload: Dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, default=str)}\n\n"


def _stage_payload(node: str, state: Dict[str, Any], generations: int) -> Dict[str, Any]:
    """Projects the shared state into just what this node has to report."""
    stage: Dict[str, Any] = {
        "node": node,
        "label": NODE_LABELS.get(node, node),
        "status": "ok",
    }

    if node == "router":
        stage["detail"] = state.get("intent", "")

    elif node == "schema_retriever":
        tables = state.get("relevant_tables") or []
        stage["detail"] = ", ".join(tables)
        stage["tables"] = tables

    elif node == "sql_generator":
        stage["detail"] = os.getenv("LLM_MODEL", "offline heuristic")
        stage["sql"] = state.get("generated_sql", "")
        stage["attempt"] = generations
        if generations > 1:
            stage["label"] = f"SQL generator (self-heal {generations})"

    elif node == "critic":
        error = state.get("sql_error")
        if error:
            stage["status"] = "error"
            stage["label"] = "Guardrail + execution"
            stage["detail"] = "rejected"
            stage["error"] = error
            stage["retry_count"] = state.get("retry_count", 0)
            stage["max_retries"] = state.get("max_retries", 2)
        else:
            result = state.get("query_result") or {}
            original = (state.get("generated_sql") or "").upper()
            sanitized = (state.get("sanitized_sql") or "").upper()
            stage["detail"] = (f"{result.get('row_count', 0)} rows / "
                               f"{result.get('latency_ms', 0)}ms")
            stage["row_count"] = result.get("row_count", 0)
            stage["latency_ms"] = result.get("latency_ms", 0)
            stage["limit_injected"] = "LIMIT" in sanitized and "LIMIT" not in original
            stage["sanitized_sql"] = state.get("sanitized_sql")
            stage["columns"] = result.get("columns") or []
            stage["rows"] = result.get("rows") or []

    elif node == "synthesizer":
        anomaly = state.get("anomaly_result")
        if anomaly and anomaly.get("anomaly_detected"):
            stage["status"] = "anomaly"
            stage["detail"] = f"{anomaly.get('count')} flagged"
        else:
            stage["detail"] = "none flagged"

    return stage


def _run_stream(question: str):
    """Blocking generator yielding SSE frames for one pipeline run."""
    generations = 0
    final: Dict[str, Any] = {}

    yield _sse("start", {"question": question,
                         "model": os.getenv("LLM_MODEL", "offline heuristic"),
                         "provider": os.getenv("LLM_PROVIDER", "offline")})

    try:
        for update in _graph.stream(_initial_state(question), stream_mode="updates"):
            for node, state in update.items():
                if not isinstance(state, dict):
                    continue
                final = state
                if node == "sql_generator":
                    generations += 1
                yield _sse("stage", _stage_payload(node, state, generations))
    except Exception as exc:
        yield _sse("failed", {"error": str(exc)})
        return

    query_result = final.get("query_result") or {}
    yield _sse("done", {
        "summary": final.get("final_summary", ""),
        "chart": final.get("visualization_spec"),
        "anomaly": final.get("anomaly_result"),
        "audit": final.get("audit_trail") or {},
        "sql": final.get("sanitized_sql"),
        "columns": query_result.get("columns") or [],
        "rows": query_result.get("rows") or [],
        "generations": generations,
    })


@app.get("/api/presets")
def presets() -> List[Dict[str, str]]:
    return PRESETS


@app.post("/api/query")
async def query(request: QueryRequest):
    question = (request.question or "").strip()
    if not question:
        async def empty():
            yield _sse("failed", {"error": "Question must not be empty."})
        return StreamingResponse(empty(), media_type="text/event-stream")

    # The graph is synchronous, so it is driven on a worker thread and its
    # frames handed back to the event loop as they are produced.
    queue: asyncio.Queue = asyncio.Queue()
    loop = asyncio.get_running_loop()
    sentinel = object()

    def produce():
        try:
            for frame in _run_stream(question):
                loop.call_soon_threadsafe(queue.put_nowait, frame)
        finally:
            loop.call_soon_threadsafe(queue.put_nowait, sentinel)

    async def consume():
        await asyncio.get_running_loop().run_in_executor(None, produce)

    task = asyncio.create_task(consume())

    async def forward():
        try:
            while True:
                frame = await queue.get()
                if frame is sentinel:
                    break
                yield frame
        finally:
            await task

    return StreamingResponse(
        forward(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/validate")
def validate(request: ValidateRequest) -> Dict[str, Any]:
    """
    Runs SQL through the AST guardrail and reports the verdict.

    Deliberately never executes the statement: this endpoint exists to
    demonstrate the guardrail, so arbitrary input is parsed and judged but
    never reaches the database.
    """
    verdict = validate_sql_guardrail(request.sql or "")
    return {
        "valid": bool(verdict.get("valid")),
        "error_type": verdict.get("error_type"),
        "message": verdict.get("message"),
        "sanitized_sql": verdict.get("sanitized_sql"),
        "executed": False,
    }


if os.path.isdir(STATIC_DIR):
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
