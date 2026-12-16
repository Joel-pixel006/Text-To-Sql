from core.schema_linker import get_linked_schema
from core.clarification_engine import analyze_ambiguity
from core.sql_generator import generate_sql, repair_sql
from core.db_executor import execute_safe_query


def print_table(columns: list[str], rows: list[tuple], max_rows: int = 15) -> None:
    """Formats SQL query results into a clean, readable ASCII table."""
    if not rows:
        print("  (0 rows returned)")
        return

    display_rows = rows[:max_rows]
    str_rows = [[str(val) if val is not None else "NULL" for val in row] for row in display_rows]
    widths = [
        max(len(col), max((len(r[i]) for r in str_rows), default=0))
        for i, col in enumerate(columns)
    ]

    header = " | ".join(col.ljust(widths[i]) for i, col in enumerate(columns))
    divider = "-+-".join("-" * w for w in widths)
    print(f"\n{header}\n{divider}")
    for row in str_rows:
        print(" | ".join(val.ljust(widths[i]) for i, val in enumerate(row)))

    if len(rows) > max_rows:
        print(f"\n... showing first {max_rows} of {len(rows)} rows.")


def run_query_pipeline(user_question: str) -> None:
    """Runs the full Schema Linking -> Clarification -> SQL Generation -> Self-Healing Execution pipeline."""
    schema_context, selected_tables = get_linked_schema(user_question)
    print(f"\n[Schema Linker] Selected tables: {', '.join(selected_tables)}")

    conversation = [{"role": "user", "content": user_question}]

    # Step 1: Clarification Loop (max 2 follow-up rounds)
    for _ in range(2):
        decision = analyze_ambiguity(schema_context, conversation)
        if not decision.needs_clarification:
            break

        print(f"\n[Clarification Needed] {decision.ambiguity_reason}")
        for idx, q in enumerate(decision.clarification_questions, start=1):
            print(f"  {idx}. {q}")

        clarification_text = "\n".join(decision.clarification_questions)
        conversation.append({"role": "assistant", "content": clarification_text})

        user_reply = input("\nYour clarification > ").strip()
        if not user_reply:
            user_reply = "Use standard defaults (delivered orders only, total payment value, top 10)."
        conversation.append({"role": "user", "content": user_reply})

    # Step 2: SQL Generation
    print("\n[SQL Generator] Writing PostgreSQL query...")
    sql_result = generate_sql(schema_context, conversation)
    print(f"[Reasoning] {sql_result.reasoning}")
    print(f"\nGenerated SQL:\n{sql_result.sql_query}\n")

    # Step 3: Safe Execution + Auto-Repair Loop (up to 2 retries)
    db_result = execute_safe_query(sql_result.sql_query)
    attempts = 0
    while not db_result["success"] and attempts < 2:
        attempts += 1
        print(f"[Auto-Repair Attempt {attempts}] Fixing DB error: {db_result['error']}")
        sql_result = repair_sql(
            schema_context=schema_context,
            conversation_history=conversation,
            failed_sql=sql_result.sql_query,
            db_error=db_result["error"],
        )
        print(f"\nRepaired SQL:\n{sql_result.sql_query}\n")
        db_result = execute_safe_query(sql_result.sql_query)

    # Step 4: Display Results
    if db_result["success"]:
        print(f"[Success] Returned {db_result['row_count']} rows:")
        print_table(db_result["columns"], db_result["rows"])
    else:
        print(f"[Failed] Could not execute query: {db_result['error']}")


def main() -> None:
    print("=" * 60)
    print("  Olist E-Commerce Text-to-SQL Clarification Engine")
    print("  Type a business question, or 'exit' to quit.")
    print("=" * 60)

    while True:
        question = input("\nAsk a question > ").strip()
        if not question:
            continue
        if question.lower() in {"exit", "quit", "q"}:
            print("Goodbye!")
            break
        run_query_pipeline(question)


if __name__ == "__main__":
    main()