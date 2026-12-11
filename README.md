# Natural Language to SQL (Text-to-SQL) Data Explorer

A minimal, beginner-friendly Python + Streamlit app that turns plain-English questions into safe, read-only SQLite queries using Gemini (`gemini-2.5-flash`) and automatically visualizes results with Plotly.

## Project Files
- `setup_db.py` — Creates `sample_sales.db` with `products` and `sales` tables and sample rows.
- `db_utils.py` — Reads database schema, validates SQL safety, runs strict read-only queries, loads CSV/Excel (`.xlsx`) files, and saves manual table edits.
- `llm_utils.py` — Calls `gemini-2.5-flash` to generate (or fix) SQLite `SELECT` queries.
- `app.py` — Streamlit web interface with Ask Questions and View & Edit Datasheet tabs, SQL preview, latency display, data table, and auto bar chart.

## Quick Start (3 Steps)

1. **Install packages and set your API key**
   ```bash
   pip install -r requirements.txt
   cp .env.example .env
   ```
   Open `.env` and replace `your_api_key_here` with your real `GEMINI_API_KEY`.

2. **Create the sample SQLite database**
   ```bash
   python setup_db.py
   ```

3. **Run the Streamlit app**
   ```bash
   streamlit run app.py
   ```
