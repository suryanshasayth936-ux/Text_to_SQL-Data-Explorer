import os

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

# Load environment variables from .env (such as GEMINI_API_KEY)
load_dotenv()

# Free-tier Gemini models, tried in this order.
# gemini-3.5-flash-lite and gemini-3.1-flash-lite each allow about 15 requests/minute
# and 500 requests/day on the free tier, with separate quotas, so falling back from one
# to the other doubles the free daily budget. gemini-3.6-flash is the last resort
# (stronger model, but only about 20 free requests/day).
# You can override the list in .env, e.g. GEMINI_MODELS=gemini-3.5-flash-lite,gemini-3.1-flash-lite
DEFAULT_MODELS = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.6-flash"]

REQUEST_TIMEOUT_MS = 20_000  # strict HTTP timeout per request (20 seconds)
MAX_OUTPUT_TOKENS = 512  # cap on output; includes the model's short "thinking" tokens
RETRY_ATTEMPTS = 1  # fail fast: no silent exponential-backoff retries inside the SDK

# HTTP status codes that mean "this model is busy or unavailable, try the next one"
FALLBACK_STATUS_CODES = {404, 429, 500, 502, 503, 504}

SYSTEM_INSTRUCTION = (
    "You are an expert SQLite assistant. "
    "Given a database schema and a user question, return ONLY a single raw SQLite SELECT query "
    "(or a WITH CTE followed by SELECT). "
    "Do NOT wrap the query in markdown backticks (```sql). "
    "Do NOT include any explanation, comments, or extra text. "
    "When comparing text values, make the comparison case-insensitive "
    "(use LOWER(column) = LOWER('value') or COLLATE NOCASE). "
    "Dates are stored as 'YYYY-MM-DD' text, so use strftime() or string ranges for date filters. "
    "If the user explicitly asks to delete, drop, update, insert, or alter data, "
    "output that raw SQL statement directly instead of refusing in plain text."
)


def get_model_list():
    """Return the ordered list of models to try (from .env or the defaults)."""
    env_value = os.getenv("GEMINI_MODELS", "").strip()
    if env_value:
        return [name.strip() for name in env_value.split(",") if name.strip()]
    return list(DEFAULT_MODELS)


def get_client(api_key):
    """Create a Gemini client with a strict timeout and no silent retries."""
    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            timeout=REQUEST_TIMEOUT_MS,
            retry_options=types.HttpRetryOptions(attempts=RETRY_ATTEMPTS),
        ),
    )


def clean_sql_output(raw_text):
    """Remove accidental markdown code fences or a leading 'sql' label from the model output."""
    text = (raw_text or "").strip()
    if text.startswith("```"):
        lines = text.splitlines()
        # Drop the opening ``` or ```sql line and closing ``` line
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    if text.lower().startswith("sql\n"):
        text = text[4:].strip()
    return text


def build_prompt(question, schema, error_context=None):
    """Build the prompt text (schema + question, plus the SQLite error when self-correcting)."""
    if error_context:
        return (
            f"Database Schema:\n{schema}\n\n"
            f"User Question: {question}\n\n"
            f"Previous Attempt Error:\n{error_context}\n\n"
            "Fix the SQL query so it runs cleanly in SQLite. Return ONLY the raw SQL query."
        )
    return (
        f"Database Schema:\n{schema}\n\n"
        f"User Question: {question}\n\n"
        "Return ONLY the raw SQLite SELECT query."
    )


def _call_model(client, model, prompt, minimal_thinking=True):
    """Send one request to one model and return the cleaned SQL text."""
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_INSTRUCTION,
        temperature=0.0,
        max_output_tokens=MAX_OUTPUT_TOKENS,
    )
    if minimal_thinking:
        # Keep "thinking" as short as possible so the output cap is spent on the SQL itself
        config.thinking_config = types.ThinkingConfig(thinking_level="minimal")

    response = client.models.generate_content(model=model, contents=prompt, config=config)

    finish_reason = None
    if response.candidates:
        finish_reason = getattr(response.candidates[0], "finish_reason", None)
    if finish_reason is not None and "MAX_TOKENS" in str(finish_reason):
        raise RuntimeError(f"{model} hit the {MAX_OUTPUT_TOKENS}-token output cap.")

    sql = clean_sql_output(response.text)
    if not sql:
        raise RuntimeError(f"{model} returned an empty response.")
    return sql


def generate_sql_with_model(question, schema, error_context=None):
    """
    Generate (or fix) a SQLite query, falling back across free-tier models.

    Returns a tuple (sql_text, model_name_used).
    """
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key or api_key == "your_api_key_here":
        raise ValueError("Missing GEMINI_API_KEY. Please set it in your .env file.")

    client = get_client(api_key)
    prompt = build_prompt(question, schema, error_context)

    failures = []
    for model in get_model_list():
        try:
            try:
                return _call_model(client, model, prompt), model
            except errors.ClientError as exc:
                # Some models reject the "minimal" thinking level: retry once without it
                if exc.code == 400 and "thinking" in str(exc).lower():
                    return _call_model(client, model, prompt, minimal_thinking=False), model
                raise
        except errors.APIError as exc:
            # Rate limit, model missing or server error: move on to the next free model
            if exc.code in FALLBACK_STATUS_CODES:
                failures.append(f"{model}: HTTP {exc.code}")
                continue
            # Bad API key or bad request: another model will not fix this, so stop now
            raise
        except Exception as exc:  # timeouts, network errors, empty or truncated output
            failures.append(f"{model}: {type(exc).__name__}: {exc}")
            continue

    raise RuntimeError("All Gemini models failed. " + " | ".join(failures))


def generate_sql(question, schema, error_context=None):
    """Generate (or fix) a SQLite SELECT query and return only the SQL text."""
    sql, _model = generate_sql_with_model(question, schema, error_context)
    return sql
