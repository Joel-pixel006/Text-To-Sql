# ClarifySQL

Live Application: https://text-to-sql-yokzcb697nvtuwsvn2dnnv.streamlit.app/

ClarifySQL is a Text-to-SQL application built to eliminate silent assumption errors when querying relational databases. Rather than immediately generating SQL from underspecified natural language questions, the system inspects relevant schema context, detects semantic and business-logic ambiguities, asks targeted follow-up questions, and compiles read-only ANSI SQL against a PostgreSQL instance of the Olist Brazilian E-Commerce dataset.

---

## Why ClarifySQL Exists

Standard single-shot Text-to-SQL pipelines frequently generate valid SQL that answers the wrong business question. On real-world e-commerce schemas, failures usually come from four issues:

1. Metric and Status Ambiguity: Questions such as "What was our total revenue in 2017?" do not specify whether shipping costs are included, whether dates filter on purchase or delivery timestamps, or whether canceled orders are excluded.
2. Entity Granularity Traps: Counting customer_id (per-order identifier) instead of customer_unique_id (distinct buyer), or confusing city names (rio de janeiro) with two-letter state codes (rj).
3. Many-to-Many Join Fan-Out: Joining order_items directly to order_payments in a single aggregation inflates payment totals on multi-item orders.
4. Categorical Formatting Mismatches: Filtering on plain English strings ('health and beauty') instead of the snake_case values stored in the database ('health_beauty').

ClarifySQL resolves these ambiguities interactively before running any query.

---

## How It Works

Every user query moves through a five-stage pipeline:

1. Schema Linker (core/schema_linker.py): Selects only the tables needed for the question and injects real sample values from PostgreSQL (such as 'health_beauty' and 'delivered') so the model matches exact database formatting.
2. Ambiguity Detector (core/clarification_engine.py): Evaluates prompt clarity using structured Pydantic outputs. If details are missing, it pauses and asks targeted follow-up questions in the UI; if the prompt is already specific, it skips straight to SQL generation.
3. ANSI SQL Generator (core/sql_generator.py): Compiles read-only SELECT or CTE queries using domain rules and few-shot examples to prevent join fan-out.
4. Safe Execution and Auto-Repair (core/db_executor.py): Executes the query against PostgreSQL. If the database returns a syntax or column error, the error message is fed back into a repair step to fix the query automatically.
5. Interactive Results (app.py): Displays the reasoning steps, generated SQL, result table, and a one-click CSV download button.

---

## Engineering Safeguards

- Read-Only Execution: Only SELECT and WITH (CTE) statements are permitted. Write and schema-altering commands (INSERT, UPDATE, DELETE, DROP, ALTER) are blocked at both prompt and execution layers.
- Historical Date Anchoring: Because the Olist dataset spans 2016 through October 2018, relative time queries anchor to MAX(order_purchase_timestamp) rather than CURRENT_DATE.
- Fan-Out Prevention: Multi-table payment queries deduplicate order IDs inside CTEs before joining order_payments.
- Structured Model Outputs: All LLM responses (ambiguity flags, clarification questions, reasoning, and final SQL) are validated against strict Pydantic schemas via the Groq API.

---

## Benchmark Evaluation

ClarifySQL was evaluated on a 12-case benchmark suite (benchmark/test_cases.py) covering revenue aggregations, month-over-month window functions, customer retention CTEs, seller delivery delays, and multi-table fan-out queries.

| Pipeline Configuration | Passed | Total | Accuracy | Improvement |
| :--- | :---: | :---: | :---: | :---: |
| Single-Shot Baseline (Without Clarification) | 7 | 12 | 58.3% | +41.6% |
| ClarifySQL (Schema Linker + Clarification Engine) | 11 | 12 | 91.7% | +33.4% |

Detailed per-case results, execution latency, and gold SQL comparisons are available in BENCHMARK_REPORT.md.

---

## Project Structure

- app.py - Streamlit chat interface, session state management, SQL viewer, and CSV export
- core/llm_client.py - Groq API wrapper with Pydantic structured output parsing
- core/schema_linker.py - Table pruning and live categorical sample-value injection
- core/clarification_engine.py - Ambiguity detection and follow-up question generation
- core/sql_generator.py - ANSI SQL generation, domain rules, and error-driven repair
- core/db_executor.py - PostgreSQL connection handling and read-only query execution
- benchmark/test_cases.py - 12 ground-truth business questions, clarification replies, and gold SQL
- benchmark/run_benchmark.py - Automated evaluation runner with numeric tolerance checks
- .github/workflows/keep_alive.yml - Scheduled 5-day database ping to prevent free-tier inactivity pause
- BENCHMARK_REPORT.md - Full benchmark breakdown
- requirements.txt - Python dependencies

---

## Running Locally

1. Clone the repository and install dependencies:
   git clone https://github.com/Joel-pixel006/Text-To-Sql.git
   cd Text-To-Sql
   python -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt

2. Create a .env file in the root directory:
   DATABASE_URL=postgresql://user:password@host:5432/postgres
   GROQ_API_KEY=gsk_your_api_key

3. Launch the Streamlit interface or run the benchmark:
   streamlit run app.py
   python benchmark/run_benchmark.py

---

## Deployment Stack

- Frontend and Hosting: Streamlit Community Cloud with encrypted secret management
- Database: Supabase PostgreSQL hosting normalized Olist tables (orders, order_items, order_payments, order_reviews, products, customers, sellers, category_translation)
- Automation: GitHub Actions workflow running SELECT 1 every 5 days to keep the Supabase instance active
