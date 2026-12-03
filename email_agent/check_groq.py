"""Check the configured Groq model without displaying credentials."""
from pathlib import Path

from dotenv import dotenv_values
from groq import APIConnectionError, APIStatusError, Groq


def main():
    config = dotenv_values(Path(__file__).parent / ".env")
    api_key = config.get("GROQ_API_KEY")
    model = config.get("GROQ_MODEL")

    if not api_key or not model:
        print("Set GROQ_API_KEY and GROQ_MODEL in email_agent/.env")
        return 1

    print("Testing Groq connection...", flush=True)
    try:
        with Groq(api_key=api_key, timeout=30.0, max_retries=1) as client:
            response = client.chat.completions.create(
                model=model,
                messages=[{
                    "role": "user",
                    "content": "Reply with exactly: Smart Inbox Groq backup working",
                }],
            )

        reply = response.choices[0].message.content if response.choices else None
        if not reply or not reply.strip():
            print("Groq returned an empty response.")
            return 1

        # Only display the expected diagnostic text, never unexpected content.
        if reply.strip() == "Smart Inbox Groq backup working":
            print(reply.strip())
        else:
            print("Groq responded successfully, but the wording differed.")
        return 0

    except APIConnectionError:
        print("Could not connect to Groq. Check network access.")
    except APIStatusError as error:
        print(f"Groq API error: HTTP {error.status_code}")
        print("Check API access, model permissions and quota.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
