# Natural Language to SQL (Text-to-SQL) Data Explorer

A lightweight Python + Streamlit app that turns plain-English questions into safe, read-only SQLite queries using Google Gemini (`gemini-3.5-flash-lite` on the free tier) and automatically visualizes results with Plotly.

## Features
- Ask questions in plain English about the sample retail database or your own CSV / Excel (`.xlsx`) file.
- Privacy-first prompting: only table names, column types and 2 sample rows are sent to Gemini, never the full data.
- Two-layer security: `is_safe_sql()` blocks anything that is not a single `SELECT` / `WITH` query, and the database is opened in read-only mode (`?mode=ro` + `PRAGMA query_only = ON`).
- One-retry self-correction: if SQLite rejects the query, the error is sent back to Gemini once to fix it.
- Auto bar chart for results with 2-30 rows and a text/date column plus a numeric column.
- Excel-like datasheet editor with an explicit "Save Changes" button (the only write path, never used by AI-generated SQL).

## Gemini model and reliability settings (`llm_utils.py`)
| Setting | Value |
|---|---|
| Default model | `gemini-3.5-flash-lite` (free tier: about 15 requests/minute, 500 requests/day) |
| Automatic fallback | `gemini-3.1-flash-lite` (separate 500/day free quota), then `gemini-3.6-flash` |
| Fallback triggers | HTTP 429 (rate limit), 404, 5xx, timeout, empty or truncated output |
| HTTP timeout | 20 seconds per request |
| SDK retries | `HttpRetryOptions(attempts=1)`, so no silent exponential-backoff waits |
| Output cap | `max_output_tokens=512` with `thinking_level="minimal"` |
| Temperature | `0.0` (deterministic SQL) |
| Caching | `@st.cache_data` (1 hour) so a repeated question makes no new API call |

Google shows exact free-tier limits per project in Google AI Studio; the numbers above are typical for a new free project. To change the model order, set `GEMINI_MODELS` in `.env`.

## Project Files
- `setup_db.py` — Creates `sample_sales.db` with `products` (15 rows) and `sales` (400 rows, Jan-Dec 2025, 4 regions). Uses a fixed random seed, so the data is the same every time.
- `db_utils.py` — Reads the schema, validates SQL safety, runs strict read-only queries, loads CSV/Excel files, and saves manual table edits.
- `llm_utils.py` — Calls Gemini with timeout, no-retry, token cap and free-model fallback to generate (or fix) SQLite `SELECT` queries.
- `app.py` — Streamlit interface with Ask Questions and View & Edit Datasheet tabs, SQL preview, model name, latency, results table and auto bar chart.
- `eval_queries.py` — Evaluation script: 40 accuracy questions, 14 attack prompts, offline security tests and average latency.

## Quick Start

1. **Install packages and set your API key**
   ```bash
   pip install -r requirements.txt
   cp .env.example .env
   ```
   Open `.env` and replace `your_api_key_here` with your `GEMINI_API_KEY` (free key from Google AI Studio).

2. **Create the sample SQLite database**
   ```bash
   python setup_db.py
   ```

3. **Run the Streamlit app**
   ```bash
   streamlit run app.py
   ```

## Testing
```bash
python eval_queries.py --offline   # security tests only, no API key needed
python eval_queries.py             # full run with Gemini (about 55 API calls, about 5 minutes)
```
Results are printed and saved to `eval_results.md` (summary tables) and `eval_results.csv` (every question with its SQL).

## Example questions
- Show total revenue by product category
- Which product generated the most revenue?
- Show monthly total revenue for 2025
- Total furniture revenue in the south region
- Top 5 products by revenue
