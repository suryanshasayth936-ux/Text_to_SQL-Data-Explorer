import os
import tempfile
import time

import plotly.express as px
import streamlit as st

from db_utils import (
    file_to_sqlite,
    get_schema,
    is_safe_sql,
    run_readonly_query,
    save_table_data,
)
from llm_utils import generate_sql_with_model

SAMPLE_DB_PATH = "sample_sales.db"
TEMP_UPLOAD_DB_PATH = os.path.join(tempfile.gettempdir(), "text_to_sql_uploaded.db")

EXAMPLE_PROMPT = "Show total revenue by product category"
CACHE_TTL_SECONDS = 3600  # repeated questions are answered from cache for 1 hour


@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner=False)
def cached_generate_sql(question, schema, error_context=None):
    """
    Cache model answers per (question, schema, error) so a repeated question
    costs no API call. Failed calls raise errors and are not cached.
    """
    return generate_sql_with_model(question, schema, error_context)


def set_example_question(prompt_text):
    """Callback that fills the input box and triggers query execution."""
    st.session_state["question_input"] = prompt_text
    st.session_state["run_requested"] = True


def render_auto_chart(df):
    """Render a Plotly bar chart when the result has 2-30 rows and text + numeric columns."""
    if len(df.columns) < 2 or not (2 <= len(df) <= 30):
        return

    numeric_cols = df.select_dtypes(include="number").columns.tolist()
    text_or_date_cols = [col for col in df.columns if col not in numeric_cols]

    if not numeric_cols or not text_or_date_cols:
        return

    x_col = text_or_date_cols[0]
    y_col = numeric_cols[0]

    fig = px.bar(
        df,
        x=x_col,
        y=y_col,
        title=f"{y_col} by {x_col}",
    )
    st.plotly_chart(fig)


def execute_question(question, db_path, schema):
    """Run the full Text-to-SQL flow: generate -> validate -> execute (with 1 retry)."""
    start_time = time.perf_counter()

    # Step 1: Generate SQL with Groq (Gemini as backup), served from cache for repeated questions
    try:
        with st.spinner("Generating SQL..."):
            sql_query, model_used = cached_generate_sql(question, schema)
    except Exception as exc:
        st.error(f"Error generating SQL: {exc}")
        return

    st.subheader("Generated SQL")
    st.caption(f"Model: {model_used}")
    st.code(sql_query, language="sql")

    # Step 2: Validate SQL safety before touching the database
    safe, reason = is_safe_sql(sql_query)
    if not safe:
        st.error(f"Security Warning: Query blocked. {reason}")
        return

    # Step 3: Execute in read-only mode (retry once if SQLite raises an error)
    try:
        df = run_readonly_query(db_path, sql_query)
    except Exception as first_error:
        st.warning(f"SQLite error on first attempt ({first_error}). Retrying once...")
        try:
            sql_query, model_used = cached_generate_sql(
                question, schema, error_context=str(first_error)
            )
            st.subheader("Retried SQL")
            st.caption(f"Model: {model_used}")
            st.code(sql_query, language="sql")

            safe, reason = is_safe_sql(sql_query)
            if not safe:
                st.error(f"Security Warning: Retried query blocked. {reason}")
                return

            df = run_readonly_query(db_path, sql_query)
        except Exception as retry_error:
            st.error(f"Query failed after retry: {retry_error}")
            return

    elapsed = time.perf_counter() - start_time
    st.caption(f"Latency: {elapsed:.2f} seconds | Rows returned: {len(df)}")

    # Step 4: Display results table and automatic bar chart
    st.subheader("Query Results")
    st.dataframe(df)
    render_auto_chart(df)


def main():
    st.set_page_config(page_title="Text-to-SQL Data Explorer", layout="wide")
    st.title("Natural Language to SQL Data Explorer")
    st.write("Ask questions in plain English and explore your SQLite data safely.")

    # Sidebar: choose data source and preview schema
    st.sidebar.header("Data Source")
    source_mode = st.sidebar.radio(
        "Choose a database:",
        ["Sample Retail Database", "Upload CSV / Excel File"],
    )

    active_db_path = None
    if source_mode == "Sample Retail Database":
        if os.path.exists(SAMPLE_DB_PATH):
            active_db_path = SAMPLE_DB_PATH
        else:
            st.error("Sample database not found. Please run `python setup_db.py` first.")
            return
    else:
        uploaded_file = st.sidebar.file_uploader(
            "Upload a CSV or Excel file",
            type=["csv", "xlsx"],
        )
        if uploaded_file is not None:
            file_id = (uploaded_file.name, uploaded_file.size)
            # Load the file into SQLite only once per upload so manual edits are preserved
            if st.session_state.get("loaded_file_id") != file_id:
                row_count, cols = file_to_sqlite(uploaded_file, TEMP_UPLOAD_DB_PATH)
                st.session_state["loaded_file_id"] = file_id
                st.session_state["loaded_file_info"] = (row_count, cols)
            row_count, cols = st.session_state["loaded_file_info"]
            st.sidebar.success(
                f"Loaded {row_count} rows into table `uploaded_data` ({len(cols)} columns)."
            )
            active_db_path = TEMP_UPLOAD_DB_PATH
        else:
            st.session_state.pop("loaded_file_id", None)
            st.session_state.pop("loaded_file_info", None)
            st.info("Upload a CSV or Excel (.xlsx) file from the sidebar to start querying it.")
            return

    schema = get_schema(active_db_path)
    with st.sidebar.expander("View Database Schema"):
        st.text(schema)

    # Main area: two tabs for querying and editing data
    tab_ask, tab_edit = st.tabs(["Ask Questions", "View & Edit Datasheet"])

    with tab_ask:
        question = st.text_input(
            "Ask a question about your data:",
            key="question_input",
            placeholder="e.g., Show total revenue by product category",
        )

        run_clicked = st.button("Run Query", type="primary")

        st.write("**Try an example:**")
        st.button(
            EXAMPLE_PROMPT,
            on_click=set_example_question,
            args=(EXAMPLE_PROMPT,),
            width="stretch",
        )

        should_run = run_clicked or st.session_state.pop("run_requested", False)
        if should_run:
            if not question.strip():
                st.warning("Please enter a question first.")
            else:
                execute_question(question.strip(), active_db_path, schema)

    with tab_edit:
        if source_mode == "Sample Retail Database":
            selected_table = st.selectbox("Select table to view:", ["products", "sales"])
        else:
            selected_table = "uploaded_data"
            st.write("Table: `uploaded_data`")

        table_df = run_readonly_query(active_db_path, f'SELECT * FROM "{selected_table}"')
        editor_key = f"editor_{selected_table}_{st.session_state.get('loaded_file_id', 'sample')}"
        edited_df = st.data_editor(
            table_df,
            num_rows="dynamic",
            width="stretch",
            key=editor_key,
        )

        if st.button("Save Changes", type="primary"):
            save_table_data(active_db_path, selected_table, edited_df)
            # Data changed, so cached answers built on the old data are no longer valid
            cached_generate_sql.clear()
            st.success(f"Saved {len(edited_df)} rows to `{selected_table}`.")


if __name__ == "__main__":
    main()
