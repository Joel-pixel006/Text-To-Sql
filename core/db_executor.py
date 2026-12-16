import os
import re
from typing import Dict, Any
import psycopg
from dotenv import load_dotenv

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")

FORBIDDEN_KEYWORDS = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|CREATE|GRANT|REVOKE|REPLACE)\b",
    re.IGNORECASE,
)


def is_safe_select(sql: str) -> tuple[bool, str]:
    """Validates that the query is strictly a single read-only SELECT statement."""
    cleaned = sql.strip().rstrip(";").strip()

    if not cleaned:
        return False, "Empty SQL query."

    # Block multiple stacked SQL statements (e.g. SELECT 1; DROP TABLE orders;)
    if ";" in cleaned:
        return False, "Multiple SQL statements are not allowed."

    # Must begin with SELECT or a CTE (WITH ...)
    if not re.match(r"^(SELECT|WITH)\b", cleaned, re.IGNORECASE):
        return False, "Only SELECT queries are permitted."

    # Block any data-modifying keywords
    match = FORBIDDEN_KEYWORDS.search(cleaned)
    if match:
        return False, f"Forbidden SQL keyword detected: {match.group(0).upper()}"

    return True, "OK"


def execute_safe_query(sql: str) -> Dict[str, Any]:
    """
    Validates and executes a read-only SQL query against Supabase PostgreSQL.
    Returns a structured dictionary with columns, rows, or error details.
    """
    safe, reason = is_safe_select(sql)
    if not safe:
        return {
            "success": False,
            "columns": [],
            "rows": [],
            "row_count": 0,
            "error": f"Security Block: {reason}",
        }

    try:
        with psycopg.connect(DATABASE_URL) as conn:
            # Enforce database-level read-only protection
            conn.read_only = True
            with conn.cursor() as cur:
                cur.execute(sql)
                columns = [desc[0] for desc in cur.description] if cur.description else []
                rows = cur.fetchall() if cur.description else []

        return {
            "success": True,
            "columns": columns,
            "rows": rows,
            "row_count": len(rows),
            "error": None,
        }
    except Exception as e:
        return {
            "success": False,
            "columns": [],
            "rows": [],
            "row_count": 0,
            "error": str(e),
        }