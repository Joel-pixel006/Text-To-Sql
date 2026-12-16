# Suggested Git Commit:
# feat(schema-linker): inject live sample row values for key categorical columns

import os
import re
from difflib import get_close_matches
import psycopg
from dotenv import load_dotenv

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")

TABLE_KEYWORDS = {
    "customers": ["customer", "buyer", "user", "city", "state", "region", "location", "zip"],
    "orders": ["order", "purchase", "status", "delivered", "shipped", "canceled", "date", "month", "year", "time", "late", "delay"],
    "order_items": ["item", "price", "revenue", "sales", "freight", "shipping", "quantity", "units", "sold"],
    "products": ["product", "category", "weight", "size", "dimension", "photo"],
    "category_translation": ["category", "english", "name", "type"],
    "order_payments": ["payment", "paid", "credit", "boleto", "voucher", "debit", "installment", "method", "value"],
    "order_reviews": ["review", "rating", "score", "star", "comment", "feedback", "satisfaction", "complaint"],
    "sellers": ["seller", "merchant", "vendor", "supplier"],
}

CORE_BRIDGE_TABLES = {"orders", "order_items"}

# Columns where exact string formatting matters (prevents 'health and beauty' vs 'health_beauty' errors)
SAMPLE_VALUE_COLUMNS = {
    "orders": ["order_status"],
    "order_payments": ["payment_type"],
    "category_translation": ["product_category_name_english"],
    "customers": ["customer_state"],
    "sellers": ["seller_state"],
}


def _fuzzy_keyword_match(user_words: list[str], keywords: list[str], cutoff: float = 0.78) -> bool:
    """Matches exact substrings OR close spelling variations/typos (e.g. 'paymnt' -> 'payment')."""
    for word in user_words:
        if len(word) < 4:
            if word in keywords:
                return True
            continue
        if any(kw in word or word in kw for kw in keywords):
            return True
        if get_close_matches(word, keywords, n=1, cutoff=cutoff):
            return True
    return False


def select_relevant_tables(user_question: str) -> list[str]:
    """Picks only the tables relevant to the user's question, even with spelling typos."""
    user_words = re.findall(r"[a-z]+", user_question.lower())
    matched = set()

    for table, keywords in TABLE_KEYWORDS.items():
        if _fuzzy_keyword_match(user_words, keywords):
            matched.add(table)

    if "products" in matched:
        matched.add("category_translation")

    if not matched:
        return list(TABLE_KEYWORDS.keys())

    matched.update(CORE_BRIDGE_TABLES)
    return sorted(matched)


def _fetch_sample_values(cur, table: str, col: str, limit: int = 5) -> str:
    """Fetches distinct real row values so the LLM sees exact casing and underscores."""
    try:
        cur.execute(
            f"SELECT DISTINCT {col} FROM {table} WHERE {col} IS NOT NULL LIMIT %s;",
            (limit,),
        )
        vals = [f"'{row[0]}'" for row in cur.fetchall() if row[0] is not None]
        return f" [examples: {', '.join(vals)}]" if vals else ""
    except Exception:
        return ""


def get_linked_schema(user_question: str) -> tuple[str, list[str]]:
    """
    Connects to Supabase PostgreSQL and builds a clean schema description
    containing ONLY the tables relevant to the user's question, enriched with sample values.
    Returns (schema_text, selected_table_names).
    """
    selected_tables = select_relevant_tables(user_question)
    schema_lines = ["Relevant Database Tables & Columns:\n"]

    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            for table in selected_tables:
                cur.execute("""
                    SELECT column_name, data_type
                    FROM information_schema.columns
                    WHERE table_schema = 'public' AND table_name = %s
                    ORDER BY ordinal_position;
                """, (table,))
                cols = cur.fetchall()

                sample_cols = SAMPLE_VALUE_COLUMNS.get(table, [])
                formatted_cols = []
                for name, dtype in cols:
                    sample_hint = _fetch_sample_values(cur, table, name) if name in sample_cols else ""
                    formatted_cols.append(f"{name} ({dtype}){sample_hint}")

                col_str = ", ".join(formatted_cols)

                cur.execute("""
                    SELECT kcu.column_name, ccu.table_name, ccu.column_name
                    FROM information_schema.table_constraints tc
                    JOIN information_schema.key_column_usage kcu
                      ON tc.constraint_name = kcu.constraint_name
                    JOIN information_schema.constraint_column_usage ccu
                      ON ccu.constraint_name = tc.constraint_name
                    WHERE tc.constraint_type = 'FOREIGN KEY' AND tc.table_name = %s;
                """, (table,))
                fks = cur.fetchall()
                fk_str = ""
                if fks:
                    fk_pairs = [f"{col} -> {ref_t}.{ref_c}" for col, ref_t, ref_c in fks]
                    fk_str = f" | Joins: {', '.join(fk_pairs)}"

                schema_lines.append(f"- **{table}**: {col_str}{fk_str}")

    return "\n".join(schema_lines), selected_tables
