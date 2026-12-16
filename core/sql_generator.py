# Suggested Git Commit:
# feat(sql-generator): add default business rules and verified few-shot SQL examples

from typing import List, Dict, Optional
from pydantic import BaseModel, ConfigDict, Field
from core.llm_client import ask_structured_llm


class SQLGenerationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reasoning: str = Field(
        description="Brief step-by-step explanation of tables joined, filters applied, and aggregations used."
    )
    sql_query: str = Field(
        description="A single, valid, read-only standard ANSI SQL SELECT query."
    )


SQL_SYSTEM_PROMPT = """You are an expert Data Analyst and SQL Engineer working with the Olist E-Commerce relational database.
Your job is to translate the user's request and any resolved clarifications into a single, accurate, read-only standard SQL query.

STRICT SQL DIALECT & SYNTAX RULES (STANDARD ANSI SQL ONLY):
1. Write ONLY clean, portable standard ANSI SQL (SELECT, JOIN, GROUP BY, HAVING, ORDER BY, LIMIT, CASE WHEN, CAST, SUBSTRING, LOWER, COALESCE, NULLIF).
2. NEVER use SQL reserved keywords as table aliases (for example, NEVER use `do`, `as`, `on`, `in`, `is`, `to`, `by`, `or`, `and`, `user`, `order`, `group`, or `end` as an alias—use descriptive aliases like `del_ord`, `o`, `oi`, `p`, `c`, `ct`).
3. NEVER use PostgreSQL-specific syntax or shortcuts:
   - Do NOT use `::numeric`, `::decimal`, `::date`, or `::varchar` -> Always use `CAST(expr AS DECIMAL(12, 2))` or `CAST(expr AS DATE)`.
   - Do NOT use `ILIKE` -> Always use `LOWER(column) = LOWER('value')` or `LOWER(column) LIKE '%value%'`.
   - Do NOT use `COUNT(*) FILTER (WHERE ...)` -> Always use `SUM(CASE WHEN ... THEN 1 ELSE 0 END)`.
   - Do NOT use `DATE_TRUNC(...)` or `TO_CHAR(...)` -> Always use `SUBSTRING(CAST(timestamp_col AS VARCHAR), 1, 7)` for `YYYY-MM`.
   - Do NOT use `EXTRACT(EPOCH FROM ...)` -> Always use `CAST(end_date AS DATE) - CAST(start_date AS DATE)` for day differences.
4. Output ONLY a single SELECT or WITH (CTE) read-only query. Never use INSERT, UPDATE, DELETE, DROP, or ALTER.

OLIST DOMAIN & DEFAULT BUSINESS RULES:
5. Historical Dataset Anchor: This dataset covers historical orders from 2016 to October 2018. Never use CURRENT_DATE or NOW() for relative dates unless explicitly instructed; anchor relative timeframes to the latest order date in the dataset (`SELECT MAX(order_purchase_timestamp) FROM orders`).
6. Customer Granularity: `customers.customer_id` is unique per order; `customers.customer_unique_id` identifies unique individual people. Use `COUNT(DISTINCT c.customer_unique_id)` when counting people.
7. Prevent Join Fan-Out: Never join `order_items` directly to `order_payments` in the same aggregation without deduplicating orders first, as multi-item orders will multiply payment totals.
8. Category Names: Join `products` with `category_translation` using `LEFT JOIN` and `COALESCE(ct.product_category_name_english, p.product_category_name)` when English category names are requested.
9. Rounding: Round all decimal/percentage metrics to 2 decimal places using `ROUND(CAST(... AS DECIMAL(12, 2)), 2)`.
10. Completed Orders Default: Unless the user explicitly asks for all/canceled orders, always filter completed orders using `o.order_status = 'delivered'` (do NOT rely on `order_delivered_customer_date IS NOT NULL`, which misses a few delivered rows).
11. Exact Sample Values: Always match categorical string values to the exact snake_case or lowercase format shown in the schema `[examples: ...]` (for example, `'health_beauty'` instead of `'health and beauty'`, and lowercase `'sp'` or `'rj'` for state codes).
12. Breakdown Questions ("How" / "Which"): When a user asks "how do customers pay" or "which categories/states...", always use `GROUP BY` to show the breakdown per group rather than returning a single combined total.
13. Location Granularity: In Olist, `customer_state` stores 2-letter lowercase codes (`'sp'`, `'rj'`) while `customer_city` stores full lowercase city names (`'sao paulo'`, `'rio de janeiro'`). Use `customer_state` when referring to the state, and `LOWER(c.customer_city) = 'rio de janeiro'` when referring to the city.

VERIFIED REFERENCE EXAMPLES (FOLLOW THESE PATTERNS):
Example 1 (Safe Multi-Table Payment Sum Without Fan-Out):
Question: What is the total payment value for delivered orders containing health and beauty products?
SQL:
WITH matching_orders AS (
    SELECT DISTINCT o.order_id
    FROM orders o
    JOIN order_items oi ON o.order_id = oi.order_id
    JOIN products p ON oi.product_id = p.product_id
    LEFT JOIN category_translation ct ON p.product_category_name = ct.product_category_name
    WHERE o.order_status = 'delivered'
      AND COALESCE(ct.product_category_name_english, p.product_category_name) = 'health_beauty'
)
SELECT ROUND(CAST(SUM(op.payment_value) AS DECIMAL(12, 2)), 2) AS total_payment
FROM order_payments op
JOIN matching_orders mo ON op.order_id = mo.order_id;

Example 2 (Payment Breakdown by Method):
Question: How do customers pay for delivered orders?
SQL:
SELECT
    op.payment_type,
    COUNT(DISTINCT o.order_id) AS total_orders,
    ROUND(CAST(SUM(op.payment_value) AS DECIMAL(12, 2)), 2) AS total_value
FROM orders o
JOIN order_payments op ON o.order_id = op.order_id
WHERE o.order_status = 'delivered'
GROUP BY op.payment_type
ORDER BY total_orders DESC;

Example 3 (Repeat Customer Percentage):
Question: What percentage of our customers are repeat buyers?
SQL:
WITH customer_orders AS (
    SELECT c.customer_unique_id, COUNT(DISTINCT o.order_id) AS order_cnt
    FROM customers c
    JOIN orders o ON c.customer_id = o.customer_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id
)
SELECT ROUND(CAST(100.0 * SUM(CASE WHEN order_cnt > 1 THEN 1 ELSE 0 END) / COUNT(*) AS DECIMAL(12, 2)), 2) AS repeat_rate
FROM customer_orders;
"""


REPAIR_SYSTEM_PROMPT = """You are an expert SQL Debugger.
A generated SQL query failed during execution. Fix the syntax or schema error while preserving the user's original intent and adhering strictly to standard ANSI SQL rules:
- NEVER use SQL reserved keywords (`do`, `user`, `order`, `group`, `end`, `as`, `on`) as table aliases.
- Use `CAST(...)`, `CASE WHEN`, `LOWER(...)`, and `SUBSTRING(...)`—never PostgreSQL-only syntax like `::numeric`, `ILIKE`, `DATE_TRUNC`, or `FILTER`.
- Match exact categorical values from schema examples (such as `'health_beauty'` and `'delivered'`).
Return a single valid read-only SELECT query.
"""


def _format_history(conversation_history: List[Dict[str, str]]) -> str:
    lines = []
    for msg in conversation_history:
        role = msg.get("role", "user").upper()
        content = msg.get("content", "").strip()
        lines.append(f"{role}: {content}")
    return "\n".join(lines)


def generate_sql(
    schema_context: Optional[str] = None,
    conversation: Optional[List[Dict[str, str]]] = None,
    schema: Optional[str] = None,
    conversation_history: Optional[List[Dict[str, str]]] = None,
) -> SQLGenerationResult:
    """Generates a standard ANSI SQL query from the linked schema and resolved conversation history."""
    active_schema = schema_context or schema or ""
    active_history = conversation or conversation_history or []

    formatted_chat = _format_history(active_history)
    user_prompt = (
        f"DATABASE SCHEMA:\n{active_schema}\n\n"
        f"CONVERSATION & CLARIFICATIONS:\n{formatted_chat}\n\n"
        "Generate the final standard ANSI SQL query."
    )

    return ask_structured_llm(
        system_prompt=SQL_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_prompt}],
        response_model=SQLGenerationResult,
    )


def repair_sql(
    schema_context: Optional[str] = None,
    conversation: Optional[List[Dict[str, str]]] = None,
    failed_sql: str = "",
    db_error: Optional[str] = None,
    schema: Optional[str] = None,
    conversation_history: Optional[List[Dict[str, str]]] = None,
    error_message: Optional[str] = None,
) -> SQLGenerationResult:
    """Repairs a failed SQL query using the database error message while keeping standard ANSI SQL syntax."""
    active_schema = schema_context or schema or ""
    active_history = conversation or conversation_history or []
    active_error = db_error or error_message or ""

    formatted_chat = _format_history(active_history)
    user_prompt = (
        f"DATABASE SCHEMA:\n{active_schema}\n\n"
        f"CONVERSATION & CLARIFICATIONS:\n{formatted_chat}\n\n"
        f"FAILED SQL:\n{failed_sql}\n\n"
        f"ERROR MESSAGE:\n{active_error}\n\n"
        "Fix the query using only standard ANSI SQL."
    )

    return ask_structured_llm(
        system_prompt=REPAIR_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_prompt}],
        response_model=SQLGenerationResult,
    )
