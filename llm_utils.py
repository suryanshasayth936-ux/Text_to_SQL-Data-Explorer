import os

import groq
from dotenv import load_dotenv
from google import genai
from google.genai import errors as genai_errors
from google.genai import types

# Load environment variables from .env (GROQ_API_KEY and/or GEMINI_API_KEY)
load_dotenv()

# Main provider: Groq (free plan, very fast inference).
# openai/gpt-oss-120b and openai/gpt-oss-20b each allow about 30 requests/minute,
# 1,000 requests/day, 8,000 tokens/minute and 200,000 tokens/day on the free plan.
# Override in .env, e.g. GROQ_MODELS=openai/gpt-oss-120b
DEFAULT_GROQ_MODELS = ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]

# Backup provider: Gemini (free tier). gemini-3.5-flash-lite and gemini-3.1-flash-lite each
# allow about 15 requests/minute and 500 requests/day; gemini-3.6-flash about 20/day.
# Override in .env, e.g. GEMINI_MODELS=gemini-3.5-flash-lite,gemini-3.1-flash-lite
DEFAULT_GEMINI_MODELS = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.6-flash"]

REQUEST_TIMEOUT_SECONDS = 20  # strict HTTP timeout per request
MAX_OUTPUT_TOKENS = 1024  # output cap; includes the model's short reasoning/"thinking" tokens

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


def _read_key(name):
    """Return an API key from the environment, ignoring the .env.example placeholder."""
    value = (os.getenv(name) or "").strip()
    if not value or value.startswith("your_"):
        return None
    return value


def _model_list(env_name, defaults):
    """Return the ordered model list for one provider (from .env or the defaults)."""
    env_value = (os.getenv(env_name) or "").strip()
    if env_value:
        return [name.strip() for name in env_value.split(",") if name.strip()]
    return list(defaults)


def get_model_plan():
    """
    Return the ordered list of (provider, model) pairs to try:
    Groq models first (if GROQ_API_KEY is set), then Gemini models (if GEMINI_API_KEY is set).
    """
    plan = []
    if _read_key("GROQ_API_KEY"):
        plan += [("groq", m) for m in _model_list("GROQ_MODELS", DEFAULT_GROQ_MODELS)]
    if _read_key("GEMINI_API_KEY"):
        plan += [("gemini", m) for m in _model_list("GEMINI_MODELS", DEFAULT_GEMINI_MODELS)]
    return plan


def get_groq_client():
    """Groq client with a strict timeout and no silent retries."""
    return groq.Groq(
        api_key=_read_key("GROQ_API_KEY"),
        timeout=REQUEST_TIMEOUT_SECONDS,
        max_retries=0,
    )


def get_gemini_client():
    """Gemini client with a strict timeout and no silent retries."""
    return genai.Client(
        api_key=_read_key("GEMINI_API_KEY"),
        http_options=types.HttpOptions(
            timeout=REQUEST_TIMEOUT_SECONDS * 1000,  # milliseconds
            retry_options=types.HttpRetryOptions(attempts=1),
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


def _call_groq(client, model, prompt):
    """Send one request to a Groq model and return the cleaned SQL text."""
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": SYSTEM_INSTRUCTION},
            {"role": "user", "content": prompt},
        ],
        temperature=0.0,
        max_completion_tokens=MAX_OUTPUT_TOKENS,
        reasoning_effort="low",  # short reasoning keeps answers fast and inside the cap
        include_reasoning=False,  # we only need the final SQL, not the reasoning text
    )
    choice = response.choices[0]
    if choice.finish_reason == "length":
        raise RuntimeError(f"{model} hit the {MAX_OUTPUT_TOKENS}-token output cap.")
    sql = clean_sql_output(choice.message.content)
    if not sql:
        raise RuntimeError(f"{model} returned an empty response.")
    return sql


def _call_gemini(client, model, prompt, minimal_thinking=True):
    """Send one request to a Gemini model and return the cleaned SQL text."""
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_INSTRUCTION,
        temperature=0.0,
        max_output_tokens=MAX_OUTPUT_TOKENS,
    )
    if minimal_thinking:
        # Keep "thinking" as short as possible so the output cap is spent on the SQL itself
        config.thinking_config = types.ThinkingConfig(thinking_level="minimal")

    try:
        response = client.models.generate_content(model=model, contents=prompt, config=config)
    except genai_errors.ClientError as exc:
        # Some models reject the "minimal" thinking level: retry once without it
        if minimal_thinking and exc.code == 400 and "thinking" in str(exc).lower():
            return _call_gemini(client, model, prompt, minimal_thinking=False)
        raise

    finish_reason = None
    if response.candidates:
        finish_reason = getattr(response.candidates[0], "finish_reason", None)
    if finish_reason is not None and "MAX_TOKENS" in str(finish_reason):
        raise RuntimeError(f"{model} hit the {MAX_OUTPUT_TOKENS}-token output cap.")

    sql = clean_sql_output(response.text)
    if not sql:
        raise RuntimeError(f"{model} returned an empty response.")
    return sql


def _status_code(exc):
    """HTTP status code of a Groq or Gemini API error, or None for timeouts and network errors."""
    if isinstance(exc, groq.APIStatusError):
        return exc.status_code
    if isinstance(exc, genai_errors.APIError):
        return exc.code
    return None


def generate_sql_with_model(question, schema, error_context=None):
    """
    Generate (or fix) a SQLite query. Tries Groq models first, then Gemini models.

    Moves to the next model on rate limits (429), missing models (404), server errors (5xx),
    timeouts, network errors, and empty or truncated output. A rejected API key (401/403/400)
    skips the rest of that provider's models.

    Returns a tuple (sql_text, model_label), e.g. ("SELECT ...", "openai/gpt-oss-120b (Groq)").
    """
    plan = get_model_plan()
    if not plan:
        raise ValueError(
            "Missing API key. Set GROQ_API_KEY (main) and/or GEMINI_API_KEY (backup) in your .env file."
        )

    prompt = build_prompt(question, schema, error_context)
    clients = {}
    skipped_providers = set()
    failures = []

    for provider, model in plan:
        if provider in skipped_providers:
            continue
        try:
            if provider == "groq":
                client = clients.setdefault("groq", get_groq_client())
                return _call_groq(client, model, prompt), f"{model} (Groq)"
            client = clients.setdefault("gemini", get_gemini_client())
            return _call_gemini(client, model, prompt), f"{model} (Gemini)"
        except Exception as exc:
            code = _status_code(exc)
            if code is not None and code not in FALLBACK_STATUS_CODES:
                # Bad key or bad request: other models from this provider will fail the same way
                skipped_providers.add(provider)
                failures.append(f"{provider} {model}: HTTP {code} ({str(exc)[:120]})")
            elif code is not None:
                failures.append(f"{provider} {model}: HTTP {code}")
            else:
                failures.append(f"{provider} {model}: {type(exc).__name__}: {str(exc)[:120]}")

    raise RuntimeError("All models failed. " + " | ".join(failures))


def generate_sql(question, schema, error_context=None):
    """Generate (or fix) a SQLite SELECT query and return only the SQL text."""
    sql, _model = generate_sql_with_model(question, schema, error_context)
    return sql
