# Natural Language to SQL (Text-to-SQL) Data Explorer

A lightweight Python + Streamlit app that turns plain-English questions into safe, read-only SQLite queries using Groq (`openai/gpt-oss-120b`, free plan) with Google Gemini (`gemini-3.5-flash-lite`, free tier) as a backup, and automatically visualizes results with Plotly.

## Presentation
The project presentation (7 slides, team askq) is here: [AskSQL Mini Project presentation (PDF)](docs/AskSQL_MiniProject_askq.pdf).

## Live example
These screenshots are from the app running on a laptop with the Groq model, using the demo file `sample_data/demo_retail_sales_data.xlsx` (50 orders). Each answer took under 1 second.

**1. Upload the demo file.** The app loads 50 rows into the table `uploaded_data` and shows its schema in the sidebar.

![Demo Excel file uploaded](docs/screenshots/01-upload-demo-file.png)

**2. "Show total revenue by product category"** gives `SELECT category, SUM(revenue) AS total_revenue FROM uploaded_data GROUP BY category`. Electronics leads with 31,730, and the app draws a bar chart by itself.

![Revenue by category](docs/screenshots/02-revenue-by-category.png)

**3. "Total revenue by region"** shows North on top with 19,555, then West (11,960), South (9,895) and East (9,705).

![Revenue by region](docs/screenshots/03-revenue-by-region.png)

**4. "How many orders for each payment method?"** gives Net Banking 15, Credit Card 14, UPI 11 and Debit Card 10.

![Orders by payment method](docs/screenshots/04-orders-by-payment-method.png)

**5. "Which order had the highest revenue?"** returns one row: ORD-1035, 10 x Laptop Pro 14 in Noida, revenue 12,000. A single row has no chart, so only the table is shown.

![Highest revenue order](docs/screenshots/05-highest-revenue-order.png)

## Features
- Ask questions in plain English about the sample retail database or your own CSV / Excel (`.xlsx`) file.
- Privacy-first prompting: only table names, column types and 2 sample rows are sent to the model, never the full data.
- Two-layer security: `is_safe_sql()` blocks anything that is not a single `SELECT` / `WITH` query, and the database is opened in read-only mode (`?mode=ro` + `PRAGMA query_only = ON`).
- One-retry self-correction: if SQLite rejects the query, the error is sent back to the model once to fix it.
- Auto bar chart for results with 2-30 rows and a text/date column plus a numeric column.
- Excel-like datasheet editor with an explicit "Save Changes" button (the only write path, never used by AI-generated SQL).

## Models and reliability settings (`llm_utils.py`)
| Setting | Value |
|---|---|
| Main model | `openai/gpt-oss-120b` on Groq (free plan: about 30 requests/minute, 1,000 requests/day, 8,000 tokens/minute, 200,000 tokens/day) |
| Fallback order | `openai/gpt-oss-20b` (Groq), then Gemini `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`, `gemini-3.6-flash` |
| Fallback triggers | HTTP 429 (rate limit), 404, 5xx, timeout, network error, empty or truncated output. A rejected API key skips the rest of that provider. |
| Keys | Only `GROQ_API_KEY` set: Groq only. Only `GEMINI_API_KEY` set: Gemini only. Neither: clear error message. |
| HTTP timeout | 20 seconds per request |
| SDK retries | Groq `max_retries=0`, Gemini `HttpRetryOptions(attempts=1)`, so no silent backoff waits |
| Output cap | 1,024 tokens, with `reasoning_effort="low"` (Groq) or `thinking_level="minimal"` (Gemini) |
| Temperature | `0.0` (deterministic SQL) |
| Caching | `@st.cache_data` (1 hour) so a repeated question makes no new API call |

Each provider shows your exact free limits in its console (Groq: Settings > Limits, Gemini: Google AI Studio). To change the model order, set `GROQ_MODELS` or `GEMINI_MODELS` in `.env`.

## Project Files
- `setup_db.py` — Creates `sample_sales.db` with `products` (15 rows) and `sales` (400 rows, Jan-Dec 2025, 4 regions). Uses a fixed random seed, so the data is the same every time.
- `db_utils.py` — Reads the schema, validates SQL safety, runs strict read-only queries, loads CSV/Excel files, and saves manual table edits.
- `llm_utils.py` — Calls Groq first and Gemini as backup, with timeout, no silent retries, token cap and free-model fallback, to generate (or fix) SQLite `SELECT` queries.
- `app.py` — Streamlit interface with Ask Questions and View & Edit Datasheet tabs, SQL preview, model name, latency, results table and auto bar chart.
- `eval_queries.py` — Evaluation script: 40 accuracy questions, 14 attack prompts, offline security tests and average latency.
- `sample_data/demo_retail_sales_data.xlsx` — Demo Excel file for the upload feature.
- `docs/` — Project presentation PDF and the app screenshots used in this README.

## Quick Start

1. **Install packages and set your API key**
   ```bash
   pip install -r requirements.txt
   cp .env.example .env
   ```
   Open `.env` and add your `GROQ_API_KEY` (free key from console.groq.com) and, as a backup, your `GEMINI_API_KEY` (free key from Google AI Studio). One key is enough to run the app.

2. **Create the sample SQLite database**
   ```bash
   python setup_db.py
   ```

3. **Run the Streamlit app**
   ```bash
   streamlit run app.py
   ```

## Try the upload feature
`sample_data/demo_retail_sales_data.xlsx` is a ready-made demo file (50 orders, 11 columns: order date, region, city, category, product, customer segment, quantity, unit price, revenue and payment method). In the app, choose **Upload CSV / Excel File** in the sidebar, upload this file, and ask questions such as "Which region earned the most revenue?".

## Testing
```bash
python eval_queries.py --offline   # security tests only, no API key needed
python eval_queries.py             # full run (about 55 model calls, about 6 minutes)
```
Results are printed and saved to `eval_results.md` (summary tables) and `eval_results.csv` (every question with its SQL). The full run needs at least one API key in `.env`.

## Example questions
- Show total revenue by product category
- Which product generated the most revenue?
- Show monthly total revenue for 2025
- Total furniture revenue in the south region
- Top 5 products by revenue
