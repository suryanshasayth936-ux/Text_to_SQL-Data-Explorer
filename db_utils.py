from pathlib import Path
import re
import sqlite3

import pandas as pd


# Destructive or state-changing SQL keywords that are never allowed
FORBIDDEN_KEYWORDS = [
    "DROP",
    "DELETE",
    "UPDATE",
    "INSERT",
    "ALTER",
    "ATTACH",
    "PRAGMA",
    "CREATE",
    "DETACH",
    "VACUUM",
    "REINDEX",
    "LOAD_EXTENSION",
]


def get_schema(db_path):
    """Return a readable summary of all tables, columns, types, and 2 sample rows."""
    db_uri = f"{Path(db_path).resolve().as_uri()}?mode=ro"
    conn = sqlite3.connect(db_uri, uri=True)
    try:
        cursor = conn.cursor()

        # Fetch all user-created tables (skip internal sqlite_* tables)
        cursor.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name;"
        )
        tables = [row[0] for row in cursor.fetchall()]

        if not tables:
            return "No tables found in database."

        schema_parts = []
        for table in tables:
            # Get column details: (cid, name, type, notnull, dflt_value, pk)
            cursor.execute(f'PRAGMA table_info("{table}");')
            columns = cursor.fetchall()

            col_lines = []
            col_names = []
            for col in columns:
                col_name = col[1]
                col_type = col[2] or "TEXT"
                pk_note = ", PRIMARY KEY" if col[5] else ""
                col_lines.append(f"  - {col_name} ({col_type}{pk_note})")
                col_names.append(col_name)

            # Fetch up to 2 sample rows so the LLM sees example values
            cursor.execute(f'SELECT * FROM "{table}" LIMIT 2;')
            sample_rows = cursor.fetchall()

            table_summary = f"Table: {table}\nColumns:\n" + "\n".join(col_lines)
            if sample_rows:
                sample_lines = [f"  {dict(zip(col_names, row))}" for row in sample_rows]
                table_summary += "\nSample rows:\n" + "\n".join(sample_lines)
            else:
                table_summary += "\nSample rows:\n  (table is empty)"

            schema_parts.append(table_summary)

        return "\n\n".join(schema_parts)
    finally:
        conn.close()


def is_safe_sql(query):
    """Validate that a SQL query is a single read-only SELECT or WITH statement."""
    if not query or not query.strip():
        return False, "SQL query is empty."

    cleaned = query.strip()

    # Allow a single trailing semicolon at the end, then block any remaining semicolons
    if cleaned.endswith(";"):
        cleaned = cleaned[:-1].strip()
    if ";" in cleaned:
        return False, "Multiple SQL statements (';') are not allowed."

    upper_sql = cleaned.upper()

    # Block destructive or configuration keywords as whole words
    for keyword in FORBIDDEN_KEYWORDS:
        if re.search(rf"\b{keyword}\b", upper_sql):
            return False, f"Forbidden SQL keyword detected: {keyword}"

    # Require the query to begin with SELECT or WITH (CTE)
    if not re.match(r"^(SELECT|WITH)\b", upper_sql):
        return False, "Only SELECT or WITH queries are allowed."

    return True, "Query passed safety checks."


def run_readonly_query(db_path, query):
    """Execute a SQL query in strict SQLite read-only mode and return a DataFrame."""
    db_uri = f"{Path(db_path).resolve().as_uri()}?mode=ro"
    conn = sqlite3.connect(db_uri, uri=True)
    try:
        # Enforce read-only mode at the SQLite engine level as a second safeguard
        conn.execute("PRAGMA query_only = ON;")
        df = pd.read_sql_query(query, conn)
        return df
    finally:
        conn.close()


def save_table_data(db_path, table_name, df):
    """Save an edited DataFrame back to a SQLite table."""
    conn = sqlite3.connect(db_path)
    try:
        df.to_sql(table_name, conn, if_exists="replace", index=False)
    finally:
        conn.close()


def file_to_sqlite(uploaded_file, db_path):
    """Load an uploaded CSV or Excel (.xlsx) file into table 'uploaded_data'."""
    file_name = getattr(uploaded_file, "name", "").lower()
    if file_name.endswith(".xlsx"):
        df = pd.read_excel(uploaded_file, engine="openpyxl")
    else:
        df = pd.read_csv(uploaded_file)

    # Replace spaces in column names with underscores so SQL queries stay simple
    df.columns = [str(col).strip().replace(" ", "_") for col in df.columns]
    save_table_data(db_path, "uploaded_data", df)

    return len(df), list(df.columns)
