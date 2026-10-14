"""
src/guardrails/ast_validator.py
Deterministic AST-based SQL guardrail using sqlglot.
Enforces read-only SELECT queries and prevents destructive mutations (DROP, DELETE, UPDATE, INSERT, ALTER).
"""

from typing import Dict, Any, Optional
import sqlglot
from sqlglot import exp

FORBIDDEN_STATEMENTS = (
    exp.Drop,
    exp.Delete,
    exp.Update,
    exp.Insert,
    exp.Alter,
    exp.Create,
    exp.TruncateTable,
    exp.Command, # PRAGMA or administrative commands
)

DEFAULT_ROW_LIMIT = 1000

def validate_sql_guardrail(sql_query: str, enforce_limit: bool = True) -> Dict[str, Any]:
    """
    Parses SQL into an Abstract Syntax Tree (AST) using DuckDB dialect.
    Ensures the query is strictly a read-only SELECT operation.
    
    Returns:
        dict: {
            "valid": bool,
            "error_type": Optional[str],
            "message": str,
            "sanitized_sql": Optional[str]
        }
    """
    if not sql_query or not sql_query.strip():
        return {
            "valid": False,
            "error_type": "EMPTY_QUERY",
            "message": "Query string is empty.",
            "sanitized_sql": None
        }

    # Clean markdown code blocks if passed accidentally by LLM
    clean_sql = sql_query.strip()
    if clean_sql.startswith("```sql"):
        clean_sql = clean_sql[6:]
    elif clean_sql.startswith("```"):
        clean_sql = clean_sql[3:]
    if clean_sql.endswith("```"):
        clean_sql = clean_sql[:-3]
    clean_sql = clean_sql.strip()

    try:
        parsed = sqlglot.parse_one(clean_sql, read="duckdb")
    except sqlglot.errors.ParseError as e:
        return {
            "valid": False,
            "error_type": "SYNTAX_ERROR",
            "message": f"SQL syntax error: {str(e)}",
            "sanitized_sql": None
        }
    except Exception as e:
        return {
            "valid": False,
            "error_type": "PARSE_EXCEPTION",
            "message": f"Failed to parse SQL: {str(e)}",
            "sanitized_sql": None
        }

    # 1. Enforce that the top-level statement is a SELECT or UNION
    if not isinstance(parsed, (exp.Select, exp.Union)):
        for forbidden in FORBIDDEN_STATEMENTS:
            if isinstance(parsed, forbidden):
                return {
                    "valid": False,
                    "error_type": "MUTATION_BLOCKED",
                    "message": f"Operation '{forbidden.__name__.upper()}' is strictly prohibited. Only read-only queries are permitted.",
                    "sanitized_sql": None
                }
        return {
            "valid": False,
            "error_type": "NON_SELECT_QUERY",
            "message": f"Only read-only SELECT queries are permitted. Detected: {type(parsed).__name__}",
            "sanitized_sql": None
        }

    # 2. Check for nested destructive statements in subqueries, CTEs, or function bodies
    for forbidden in FORBIDDEN_STATEMENTS:
        if parsed.find(forbidden):
            return {
                "valid": False,
                "error_type": "NESTED_MUTATION_BLOCKED",
                "message": f"Forbidden statement '{forbidden.__name__.upper()}' detected inside query body.",
                "sanitized_sql": None
            }

    # 3. Optional: Enforce row limit to prevent unbounded memory consumption
    if enforce_limit and isinstance(parsed, exp.Select):
        if not parsed.args.get("limit"):
            parsed = parsed.limit(DEFAULT_ROW_LIMIT)

    sanitized = parsed.sql(dialect="duckdb")

    return {
        "valid": True,
        "error_type": None,
        "message": "AST validation passed. Query is read-only.",
        "sanitized_sql": sanitized
    }
