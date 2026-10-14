import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.guardrails.ast_validator import validate_sql_guardrail

def test_valid_select_query():
    sql = "SELECT org_name, plan_tier FROM organizations WHERE status = 'active'"
    result = validate_sql_guardrail(sql)
    assert result["valid"] is True
    assert "LIMIT 1000" in result["sanitized_sql"]

def test_blocks_drop_table():
    sql = "DROP TABLE organizations;"
    result = validate_sql_guardrail(sql)
    assert result["valid"] is False
    assert result["error_type"] == "MUTATION_BLOCKED"

def test_blocks_delete_from():
    sql = "DELETE FROM support_tickets WHERE priority = 'P3';"
    result = validate_sql_guardrail(sql)
    assert result["valid"] is False
    assert result["error_type"] == "MUTATION_BLOCKED"

def test_blocks_update():
    sql = "UPDATE organizations SET status = 'active';"
    result = validate_sql_guardrail(sql)
    assert result["valid"] is False
    assert result["error_type"] == "MUTATION_BLOCKED"

def test_blocks_insert_into():
    sql = "INSERT INTO users (user_id, email) VALUES ('USR-999', 'hacker@bad.com');"
    result = validate_sql_guardrail(sql)
    assert result["valid"] is False
    assert result["error_type"] == "MUTATION_BLOCKED"

def test_blocks_nested_mutation_in_subquery():
    # Attempting to sneak a drop inside a subquery
    sql = "SELECT * FROM (DROP TABLE users)"
    result = validate_sql_guardrail(sql)
    assert result["valid"] is False

def test_allows_complex_joins_and_ctes():
    sql = """
    WITH monthly_revenue AS (
        SELECT org_id, SUM(amount) AS total_rev
        FROM invoices
        GROUP BY org_id
    )
    SELECT o.org_name, m.total_rev
    FROM organizations o
    JOIN monthly_revenue m ON o.org_id = m.org_id
    ORDER BY m.total_rev DESC
    LIMIT 10;
    """
    result = validate_sql_guardrail(sql)
    assert result["valid"] is True
    assert "LIMIT 10" in result["sanitized_sql"]

if __name__ == "__main__":
    print("Running AST Guardrail Unit Tests...")
    test_valid_select_query()
    test_blocks_drop_table()
    test_blocks_delete_from()
    test_blocks_update()
    test_blocks_insert_into()
    test_blocks_nested_mutation_in_subquery()
    test_allows_complex_joins_and_ctes()
    print("✓ All 7 AST Guardrail tests passed successfully!")
