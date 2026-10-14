"""
src/tools/db_tools.py
Safe database execution tools connecting to DuckDB.
Enforces read-only database connections and AST guardrails.
"""

import os
import json
import time
from typing import Dict, Any, List, Optional
import duckdb

from src.guardrails.ast_validator import validate_sql_guardrail

DB_PATH = os.path.join(os.path.dirname(__file__), "../../data/enterprise_saas.duckdb")
SCHEMA_CATALOG_PATH = os.path.join(os.path.dirname(__file__), "../../data/schema_catalog.json")

def get_schema_catalog() -> Dict[str, Any]:
    """Returns the full schema catalog and business glossary."""
    if not os.path.exists(SCHEMA_CATALOG_PATH):
        raise FileNotFoundError(f"Schema catalog not found at {SCHEMA_CATALOG_PATH}")
    with open(SCHEMA_CATALOG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)

def execute_safe_query(sql_query: str, db_path: Optional[str] = None) -> Dict[str, Any]:
    """
    Executes a SQL query against DuckDB after passing it through AST guardrails.
    Guaranteed read-only connection.
    
    Returns:
        dict: {
            "success": bool,
            "columns": List[str],
            "rows": List[List[Any]],
            "row_count": int,
            "latency_ms": float,
            "sanitized_sql": str,
            "error": Optional[str]
        }
    """
    target_db = db_path or DB_PATH
    
    # 1. Enforce AST Guardrail (blocks DROP, DELETE, INSERT, etc.)
    guardrail_result = validate_sql_guardrail(sql_query)
    if not guardrail_result["valid"]:
        return {
            "success": False,
            "columns": [],
            "rows": [],
            "row_count": 0,
            "latency_ms": 0.0,
            "sanitized_sql": sql_query,
            "error": f"Guardrail Violation [{guardrail_result['error_type']}]: {guardrail_result['message']}"
        }

    sanitized_sql = guardrail_result["sanitized_sql"]

    # 2. Execute query on read-only DuckDB connection
    start_time = time.time()
    try:
        con = duckdb.connect(target_db, read_only=True)
        cursor = con.execute(sanitized_sql)
        description = cursor.description
        columns = [col[0] for col in description] if description else []
        rows = cursor.fetchall()
        con.close()
        
        latency_ms = round((time.time() - start_time) * 1000, 2)
        
        # Convert any datetime/date objects in rows to strings for clean JSON serialization
        serialized_rows = []
        for r in rows:
            serialized_rows.append([str(val) if hasattr(val, "isoformat") else val for val in r])

        return {
            "success": True,
            "columns": columns,
            "rows": serialized_rows,
            "row_count": len(serialized_rows),
            "latency_ms": latency_ms,
            "sanitized_sql": sanitized_sql,
            "error": None
        }

    except Exception as e:
        latency_ms = round((time.time() - start_time) * 1000, 2)
        return {
            "success": False,
            "columns": [],
            "rows": [],
            "row_count": 0,
            "latency_ms": latency_ms,
            "sanitized_sql": sanitized_sql,
            "error": f"Database Execution Error: {str(e)}"
        }
