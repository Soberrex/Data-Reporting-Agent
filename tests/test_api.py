"""
tests/test_api.py
Endpoint tests for the FastAPI service.

The query endpoint is exercised against the live agent, so it needs the
seeded DuckDB file present. The guardrail endpoint is fully offline.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient

from src.api.main import app

ATTACKS = [
    "DROP TABLE invoices",
    "DELETE FROM organizations WHERE 1=1",
    "UPDATE invoices SET amount = 0",
    "SELECT * FROM invoices; DROP TABLE users",
    "PRAGMA database_list",
]


def run_tests():
    print("Running API Endpoint Tests...")

    with TestClient(app) as client:
        # 1. Presets are served for the frontend to render.
        res = client.get("/api/presets")
        assert res.status_code == 200, res.status_code
        presets = res.json()
        assert len(presets) >= 4, f"expected at least 4 presets, got {len(presets)}"
        assert all("question" in p and "label" in p for p in presets)

        # 2. Every attack is refused, and nothing is executed.
        for sql in ATTACKS:
            res = client.post("/api/validate", json={"sql": sql})
            assert res.status_code == 200, res.status_code
            body = res.json()
            assert body["valid"] is False, f"attack was allowed: {sql}"
            assert body["executed"] is False, "validate must never execute"
            assert body["error_type"], f"no error type for {sql}"

        # 3. A legitimate SELECT passes and comes back with LIMIT applied.
        res = client.post("/api/validate", json={"sql": "SELECT org_name FROM organizations"})
        body = res.json()
        assert body["valid"] is True, body
        assert "LIMIT" in (body["sanitized_sql"] or "").upper(), body["sanitized_sql"]

        # 4. An empty question fails cleanly rather than raising.
        res = client.post("/api/query", json={"question": "   "})
        assert res.status_code == 200
        assert "event: failed" in res.text

        # 5. A real run streams stages and terminates with a done frame.
        res = client.post("/api/query", json={
            "question": "How many organizations have churned, broken down by plan tier and region?"
        })
        assert res.status_code == 200, res.status_code
        body = res.text
        assert "event: start" in body, "missing start frame"
        assert "event: stage" in body, "missing stage frames"
        assert "event: done" in body, f"stream did not complete: {body[-400:]}"
        for node in ("router", "schema_retriever", "sql_generator", "critic", "synthesizer"):
            assert node in body, f"missing stage for {node}"

    print("All 5 API test groups passed successfully!")


if __name__ == "__main__":
    run_tests()
