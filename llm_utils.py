import os

from dotenv import load_dotenv
from google import genai
from google.genai import types

# Load environment variables from .env (such as GEMINI_API_KEY)
load_dotenv()

SYSTEM_INSTRUCTION = (
    "You are an expert SQLite assistant. "
    "Given a database schema and a user question, return ONLY a single raw SQLite SELECT query "
    "(or a WITH CTE followed by SELECT). "
    "Do NOT wrap the query in markdown backticks (```sql). "
    "Do NOT include any explanation, comments, or extra text. "
    "If the user explicitly asks to delete, drop, update, insert, or alter data, "
    "output that raw SQL statement directly instead of refusing in plain text."
)


def clean_sql_output(raw_text):
    """Remove accidental markdown code fences if the model includes them."""
    text = (raw_text or "").strip()
    if text.startswith("```"):
        lines = text.splitlines()
        # Drop the opening ``` or ```sql line and closing ``` line
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    return text


def generate_sql(question, schema, error_context=None):
    """Generate (or fix) a SQLite SELECT query using gemini-2.5-flash."""
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key or api_key == "your_api_key_here":
        raise ValueError("Missing GEMINI_API_KEY. Please set it in your .env file.")

    client = genai.Client(api_key=api_key)

    if error_context:
        prompt = (
            f"Database Schema:\n{schema}\n\n"
            f"User Question: {question}\n\n"
            f"Previous Attempt Error:\n{error_context}\n\n"
            "Fix the SQL query so it runs cleanly in SQLite. Return ONLY the raw SQL query."
        )
    else:
        prompt = (
            f"Database Schema:\n{schema}\n\n"
            f"User Question: {question}\n\n"
            "Return ONLY the raw SQLite SELECT query."
        )

    response = client.models.generate_content(
        model="gemini-3.5-flash",
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_INSTRUCTION,
            temperature=0.0,
        ),
    )

    return clean_sql_output(response.text)
