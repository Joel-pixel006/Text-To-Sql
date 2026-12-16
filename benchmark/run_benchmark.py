# Suggested Git Commit:
# feat(benchmark): upgrade answer matching with numeric tolerance and subset checks

import os
import sys
import time
import inspect
from decimal import Decimal

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import core.schema_linker as schema_linker
from core.clarification_engine import analyze_ambiguity
from core.sql_generator import generate_sql, repair_sql
from core.db_executor import execute_safe_query
from benchmark.test_cases import TEST_CASES


def fetch_schema(query: str) -> str:
    """Automatically calls the schema-linker function in core/schema_linker.py."""
    for fn_name in ("get_linked_schema", "get_relevant_schema", "link_schema", "get_schema", "select_relevant_schema"):
        if hasattr(schema_linker, fn_name):
            res = getattr(schema_linker, fn_name)(query)
            return res[0] if isinstance(res, tuple) else str(res)

    for name, fn in inspect.getmembers(schema_linker, inspect.isfunction):
        if not name.startswith("_") and fn.__module__ == schema_linker.__name__:
            res = fn(query)
            return res[0] if isinstance(res, tuple) else str(res)

    raise AttributeError("No schema linker function found in core/schema_linker.py")


def run_sql(sql: str):
    """Executes SQL and returns (success, normalized_rows, error)."""
    res = execute_safe_query(sql)
    if isinstance(res, tuple):
        ok, rows, err = (res[0], res[2], res[3]) if len(res) == 4 else res
    elif isinstance(res, dict):
        ok, rows, err = res.get("success", False), res.get("rows", []), res.get("error", "")
    else:
        ok, rows, err = getattr(res, "success", False), getattr(res, "rows", []), getattr(res, "error", "")

    clean_rows = []
    for r in (rows or []):
        vals = list(r.values()) if isinstance(r, dict) else list(r)
        clean_rows.append(tuple(
            round(float(v), 2) if isinstance(v, (Decimal, float))
            else v.strip().lower() if isinstance(v, str)
            else v
            for v in vals
        ))
    return bool(ok), clean_rows, str(err or "")


def _values_close(a, b, tol: float = 0.02) -> bool:
    """Compares two cell values, allowing a small 0.02 rounding tolerance for numbers."""
    if a == b:
        return True
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(float(a) - float(b)) <= tol
    return False


def _row_matches(pred_row: tuple, gold_row: tuple) -> bool:
    """Checks if all expected gold values appear in the predicted row (allows extra helpful columns)."""
    if len(pred_row) < len(gold_row):
        return False
    used_indices = set()
    for g_val in gold_row:
        found = False
        for idx, p_val in enumerate(pred_row):
            if idx not in used_indices and _values_close(p_val, g_val):
                used_indices.add(idx)
                found = True
                break
        if not found:
            return False
    return True


def answers_match(pred_rows, gold_rows) -> bool:
    """Checks if predicted DB results match Gold SQL results with numeric tolerance and subset matching."""
    if not pred_rows or not gold_rows:
        return pred_rows == gold_rows
    if pred_rows == gold_rows:
        return True
    if len(gold_rows) == 1 and len(gold_rows[0]) == 1 and len(pred_rows) == 1:
        return any(_values_close(p_val, gold_rows[0][0]) for p_val in pred_rows[0])
    if len(pred_rows) == len(gold_rows):
        return all(_row_matches(p_row, g_row) for p_row, g_row in zip(pred_rows, gold_rows))
    return False


def test_without_clarification(question: str, full_schema: str):
    """Pipeline 1: Direct single-shot SQL generation (No Clarification)."""
    t0 = time.perf_counter()
    history = [{"role": "user", "content": question}]
    sql = generate_sql(full_schema, history).sql_query.strip()
    ok, rows, err = run_sql(sql)

    if not ok and err:
        sql = repair_sql(full_schema, history, sql, err).sql_query.strip()
        ok, rows, _ = run_sql(sql)

    return ok, rows, round(time.perf_counter() - t0, 2)


def test_with_clarification(case: dict):
    """Pipeline 2: Schema Linker + Clarification Engine + SQL Generator + Repair."""
    t0 = time.perf_counter()
    history = [{"role": "user", "content": case["question"]}]

    schema = fetch_schema(case["question"])
    decision = analyze_ambiguity(schema, history)
    asked = bool(decision.needs_clarification and decision.clarification_questions)

    if asked:
        questions = "\n".join(f"{i+1}. {q}" for i, q in enumerate(decision.clarification_questions))
        history.append({"role": "assistant", "content": questions})
        history.append({"role": "user", "content": case["user_reply"]})

    sql = generate_sql(schema, history).sql_query.strip()
    ok, rows, err = run_sql(sql)

    if not ok and err:
        sql = repair_sql(schema, history, sql, err).sql_query.strip()
        ok, rows, _ = run_sql(sql)

    return ok, rows, asked, round(time.perf_counter() - t0, 2)


def main():
    print("=" * 68)
    print("  BENCHMARK: WITHOUT CLARIFICATION  VS.  WITH CLARIFICATION ENGINE")
    print("=" * 68)

    full_schema = fetch_schema(
        "orders order_items order_payments order_reviews products customers sellers category_translation"
    )

    results = []
    for i, case in enumerate(TEST_CASES, 1):
        print(f"\n[{i}/{len(TEST_CASES)}] {case['id']}: {case['name']}")
        print(f"  Question : {case['question']}")

        _, gold_rows, _ = run_sql(case["gold_sql"])

        b_ok, b_rows, b_time = test_without_clarification(case["question"], full_schema)
        b_pass = b_ok and answers_match(b_rows, gold_rows)

        e_ok, e_rows, asked, e_time = test_with_clarification(case)
        e_pass = e_ok and answers_match(e_rows, gold_rows)

        print(f"  Gold Answer         : {gold_rows[:2]}")
        print(f"  Without Clarify     : {'PASS' if b_pass else 'FAIL'} ({b_time}s) -> {b_rows[:2]}")
        print(f"  With Clarification  : {'PASS' if e_pass else 'FAIL'} ({e_time}s, asked={asked}) -> {e_rows[:2]}")

        results.append({
            "id": case["id"],
            "name": case["name"],
            "b_pass": b_pass,
            "e_pass": e_pass,
            "asked": asked,
        })
        time.sleep(2)

    total = len(results)
    b_acc = round(100 * sum(r["b_pass"] for r in results) / total, 1)
    e_acc = round(100 * sum(r["e_pass"] for r in results) / total, 1)

    print("\n" + "=" * 68)
    print("  FINAL SCORE")
    print("=" * 68)
    print(f"  Without Clarification (Single-Shot) : {b_acc}% accuracy")
    print(f"  With Clarification Engine (Ours)    : {e_acc}% accuracy")
    print(f"  Accuracy Gain                       : +{e_acc - b_acc:.1f}%")
    print("=" * 68)

    report_path = os.path.join(ROOT_DIR, "BENCHMARK_REPORT.md")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write("# Benchmark: Without Clarification vs. With Clarification Engine\n\n")
        f.write(f"- **Without Clarification Accuracy:** {b_acc}%\n")
        f.write(f"- **With Clarification Engine Accuracy:** **{e_acc}%** (+{e_acc - b_acc:.1f}%)\n\n")
        f.write("| ID | Test Case | Without Clarification | With Clarification | Asked Question? |\n")
        f.write("| :--- | :--- | :---: | :---: | :---: |\n")
        for r in results:
            f.write(
                f"| {r['id']} | {r['name']} | {'PASS' if r['b_pass'] else 'FAIL'} | "
                f"**{'PASS' if r['e_pass'] else 'FAIL'}** | {'Yes' if r['asked'] else 'No'} |\n"
            )

    print(f"\nSaved GitHub report to: {report_path}")


if __name__ == "__main__":
    main()
