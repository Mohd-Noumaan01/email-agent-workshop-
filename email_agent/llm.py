"""One validated JSON interface for Gemini and the optional Groq backup."""
import json
import logging
import os
from pathlib import Path

from dotenv import dotenv_values
from google import genai
from google.genai import types
from groq import Groq
from pydantic import ConfigDict, TypeAdapter, create_model

logger = logging.getLogger(__name__)


class LLMError(RuntimeError):
    """Safe, credential-free error suitable for the activity log."""


def _strict_schema(value):
    """Groq strict mode requires closed objects with all fields required."""
    if isinstance(value, dict):
        for child in list(value.values()):
            _strict_schema(child)
        if value.get("type") == "object":
            value["additionalProperties"] = False
            value["required"] = list(value.get("properties", {}))
    elif isinstance(value, list):
        for child in value:
            _strict_schema(child)
    return value


def _gemini(config, instructions, payload, schema):
    if not config.get("GEMINI_API_KEY") or not config.get("GEMINI_MODEL"):
        raise LLMError("Gemini is not configured")
    with genai.Client(
        api_key=config["GEMINI_API_KEY"],
        http_options=types.HttpOptions(
            timeout=30000,
            retry_options=types.HttpRetryOptions(
                attempts=2, initial_delay=3, max_delay=3, jitter=0,
                http_status_codes=[408, 429, 500, 502, 503, 504],
            ),
        ),
    ) as client:
        response = client.models.generate_content(
            model=config["GEMINI_MODEL"],
            contents=json.dumps(payload, ensure_ascii=False),
            config=types.GenerateContentConfig(
                system_instruction=instructions,
                response_mime_type="application/json",
                response_schema=schema,
            ),
        )
    if not response.text:
        raise LLMError("Gemini returned an empty response")
    return TypeAdapter(schema).validate_json(response.text)


def _groq(config, instructions, payload, schema):
    if not config.get("GROQ_API_KEY") or not config.get("GROQ_MODEL"):
        raise LLMError("Groq is not configured")
    # An object envelope also supports tools whose actual result is a list.
    envelope = create_model(
        "StructuredResult", __config__=ConfigDict(extra="forbid"),
        result=(schema, ...),
    )
    response_format = {
        "type": "json_schema",
        "json_schema": {
            "name": "smart_inbox_result",
            "strict": True,
            "schema": _strict_schema(envelope.model_json_schema()),
        },
    }
    with Groq(
        api_key=config["GROQ_API_KEY"], timeout=30.0, max_retries=1,
    ) as client:
        response = client.chat.completions.create(
            model=config["GROQ_MODEL"],
            messages=[
                {"role": "system", "content": instructions + (
                    '\nReturn a JSON object with a "result" field containing '
                    'the requested result. Match the supplied JSON schema.'
                )},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
            ],
            response_format=response_format,
        )
    text = response.choices[0].message.content if response.choices else None
    if not text:
        raise LLMError("Groq returned an empty response")
    return envelope.model_validate_json(text).result


def _safe_failure(error):
    # Raw SDK exceptions can contain URLs/headers; never log their bodies.
    code = getattr(error, "status_code", None) or getattr(error, "code", None)
    return type(error).__name__ + (f", HTTP {code}" if isinstance(code, int) else "")


def generate_structured(instructions, payload, schema):
    """Return validated models, trying Gemini then Groq in auto mode.

    LLM_PROVIDER can be auto (default), gemini, or groq. The process environment
    can override provider selection for a test without modifying .env or keys.
    """
    config = dotenv_values(Path(__file__).parent / ".env")
    mode = os.environ.get("LLM_PROVIDER", config.get("LLM_PROVIDER") or "auto")
    if mode not in {"auto", "gemini", "groq"}:
        raise LLMError("LLM_PROVIDER must be auto, gemini or groq.")

    failures = []
    providers = [("Gemini", _gemini), ("Groq", _groq)] if mode == "auto" else [
        ("Gemini", _gemini) if mode == "gemini" else ("Groq", _groq)
    ]
    for name, request in providers:
        prefix = "GEMINI" if name == "Gemini" else "GROQ"
        if not config.get(f"{prefix}_API_KEY") or not config.get(f"{prefix}_MODEL"):
            failures.append(f"{name} is not configured")
            continue
        try:
            return request(config, instructions, payload, schema)
        except Exception as error:
            summary = f"{name} failed ({_safe_failure(error)})"
            failures.append(summary)
            logger.warning("%s%s", summary, "; trying Groq backup" if name == "Gemini" and mode == "auto" else "")

    raise LLMError("; ".join(failures) + ". Check provider access/configuration.") from None
