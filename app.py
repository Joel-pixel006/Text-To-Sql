import inspect
import json
from pathlib import Path
import pandas as pd
import streamlit as st

import core.schema_linker as schema_linker
from core.clarification_engine import analyze_ambiguity
from core.db_executor import execute_safe_query
from core.sql_generator import generate_sql, repair_sql

HISTORY_FILE = Path("chat_history.json")
SAMPLES = [
    "Customers in Sao Paulo",
    "Top 5 product categories last month",
    "Total revenue in 2017",
    "Late delivery rate (%)",
    "Repeat buyer retention rate",
]


def load_history() -> list[dict]:
    if not HISTORY_FILE.exists():
        return []
    try:
        items = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        for item in items:
            if "df_records" in item:
                item["df"] = pd.DataFrame(item.pop("df_records"), columns=item.pop("df_columns", None))
        return items
    except Exception:
        return []


def save_history(messages: list[dict]) -> None:
    out = []
    for msg in messages:
        copy = dict(msg)
        if isinstance(copy.get("df"), pd.DataFrame):
            df = copy.pop("df")
            copy["df_records"] = df.to_dict(orient="records")
            copy["df_columns"] = list(df.columns)
        out.append(copy)
    HISTORY_FILE.write_text(json.dumps(out, indent=2, default=str), encoding="utf-8")


def reset_query_state() -> None:
    st.session_state.llm_history = []
    st.session_state.schema_context = ""
    st.session_state.clarify_round = 0


def fetch_schema(query: str) -> tuple[str, list[str]]:
    for fn_name in ("get_relevant_schema", "link_schema", "get_schema", "select_relevant_schema"):
        if hasattr(schema_linker, fn_name):
            res = getattr(schema_linker, fn_name)(query)
            return (res[0], list(res[1])) if isinstance(res, tuple) else (str(res), [])
    for name, fn in inspect.getmembers(schema_linker, inspect.isfunction):
        if not name.startswith("_") and fn.__module__ == schema_linker.__name__:
            res = fn(query)
            return (res[0], list(res[1])) if isinstance(res, tuple) else (str(res), [])
    raise AttributeError("No schema linker function found in core/schema_linker.py")


def run_safe_sql(sql: str) -> tuple[bool, list[str], list, str]:
    res = execute_safe_query(sql)
    if isinstance(res, dict):
        return res.get("success", False), res.get("columns", []), res.get("rows", []), res.get("error", "")
    if isinstance(res, tuple):
        return (res[0], res[1], res[2], res[3]) if len(res) == 4 else (res[0], [], res[1], res[2])
    return getattr(res, "success", False), getattr(res, "columns", []), getattr(res, "rows", []), getattr(res, "error", "")


# --- Setup ---
st.set_page_config(page_title="ClarifySQL", layout="wide")

if "messages" not in st.session_state:
    st.session_state.messages = load_history()
    st.session_state.selected_tables = []
    reset_query_state()

# --- Sidebar ---
with st.sidebar:
    st.title("ClarifySQL")
    st.caption("Connected DB: Olist E-Commerce • ANSI SQL (Read-Only)")

    if st.button("Clear chat", key="clear_chat", use_container_width="stretch"):
        if HISTORY_FILE.exists():
            HISTORY_FILE.unlink()
        st.session_state.messages = []
        st.session_state.selected_tables = []
        reset_query_state()
        st.rerun()

    st.divider()
    st.caption("Sample Questions")
    for idx, sample in enumerate(SAMPLES):
        if st.button(sample, key=f"sample_{idx}", use_container_width=True):
            reset_query_state()
            st.session_state.queued_prompt = sample
            st.rerun()

    if st.session_state.selected_tables:
        st.divider()
        st.caption("Linked Tables")
        st.code("\n".join(st.session_state.selected_tables), language=None)

# --- Main View ---
st.header("ClarifySQL")
st.caption("Resolves ambiguous business terms before generating and running ANSI SQL.")

for idx, msg in enumerate(st.session_state.messages):
    with st.chat_message(msg["role"]):
        if msg["role"] == "user":
            if msg.get("is_clarification"):
                st.caption("Clarification")
            st.write(msg["content"])

        elif msg["kind"] == "clarification":
            if msg.get("reasoning"):
                st.write(msg["reasoning"])
            for q_idx, q in enumerate(msg["questions"], 1):
                st.markdown(f"**{q_idx}.** {q}")

        elif msg["kind"] == "result":
            df: pd.DataFrame = msg["df"]
            tables = ", ".join(msg.get("tables", []))
            st.caption(f"{len(df)} row(s) • Tables: {tables}")
            st.write(msg["reasoning"])

            tab_data, tab_sql = st.tabs(["Results", "SQL"])
            with tab_data:
                st.dataframe(df, use_container_width=True, hide_index=True)
                st.download_button(
                    "Download CSV",
                    data=df.to_csv(index=False).encode("utf-8"),
                    file_name=f"query_{idx}.csv",
                    mime="text/csv",
                    key=f"csv_{idx}",
                )
            with tab_sql:
                st.code(msg["sql"], language="sql")

        elif msg["kind"] == "error":
            st.error(msg["error"])
            st.code(msg["sql"], language="sql")

# --- Input ---
awaiting = st.session_state.clarify_round > 0
prompt = st.chat_input(
    "Answer the clarification question(s) above..." if awaiting else "Ask a question about your data..."
)
if "queued_prompt" in st.session_state:
    prompt = st.session_state.pop("queued_prompt")

if prompt:
    # Prevent duplicate consecutive entries if Streamlit triggers twice
    if not st.session_state.messages or st.session_state.messages[-1] != {
        "role": "user",
        "content": prompt,
        "is_clarification": awaiting,
    }:
        st.session_state.messages.append(
            {"role": "user", "content": prompt, "is_clarification": awaiting}
        )

    # Render the user bubble once while waiting for the LLM
    live_user_slot = st.empty()
    with live_user_slot.chat_message("user"):
        if awaiting:
            st.caption("Clarification")
        st.write(prompt)

    llm_prompt = (
        f"{prompt}\n\n(Only mark the specific numbered question(s) answered above as resolved; "
        "ask any remaining unanswered questions.)"
        if awaiting
        else prompt
    )
    st.session_state.llm_history.append({"role": "user", "content": llm_prompt})

    with st.spinner("Analyzing query..."):
        if not st.session_state.schema_context:
            schema_text, tables = fetch_schema(prompt)
            st.session_state.schema_context = schema_text
            st.session_state.selected_tables = tables

        decision = (
            analyze_ambiguity(st.session_state.schema_context, st.session_state.llm_history)
            if st.session_state.clarify_round < 3
            else None
        )

        if decision and decision.needs_clarification and decision.clarification_questions:
            reason = next(
                (getattr(decision, f) for f in ("reasoning", "reason", "ambiguity_reason") if getattr(decision, f, None)),
                "",
            )
            questions = list(decision.clarification_questions)
            st.session_state.messages.append(
                {"role": "assistant", "kind": "clarification", "reasoning": reason, "questions": questions}
            )
            q_text = "\n".join(f"{i}. {q}" for i, q in enumerate(questions, 1))
            st.session_state.llm_history.append({"role": "assistant", "content": f"{reason}\n{q_text}".strip()})
            st.session_state.clarify_round += 1
        else:
            sql_res = generate_sql(st.session_state.schema_context, st.session_state.llm_history)
            sql, reasoning = sql_res.sql_query.strip(), sql_res.reasoning
            ok, cols, rows, err = run_safe_sql(sql)

            if not ok and err:
                repaired = repair_sql(st.session_state.schema_context, st.session_state.llm_history, sql, err)
                sql, reasoning = repaired.sql_query.strip(), repaired.reasoning
                ok, cols, rows, err = run_safe_sql(sql)

            if ok:
                df = pd.DataFrame(rows) if (rows and isinstance(rows[0], dict)) else pd.DataFrame(rows, columns=cols or None)
                st.session_state.messages.append(
                    {
                        "role": "assistant",
                        "kind": "result",
                        "df": df,
                        "sql": sql,
                        "reasoning": reasoning,
                        "tables": list(st.session_state.selected_tables),
                    }
                )
            else:
                st.session_state.messages.append({"role": "assistant", "kind": "error", "sql": sql, "error": err})

            reset_query_state()

    save_history(st.session_state.messages)
    st.rerun()

