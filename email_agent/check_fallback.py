r"""Opt-in live check: simulate Gemini outage, use actual Groq for a full run.

Run from the repo root with .\email_agent\.venv\Scripts\python.exe
email_agent/check_fallback.py. This makes live API requests on fictional data.
"""
import os
import argparse
from unittest.mock import patch

import llm
import agent
from agent import run_agent, print_event


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--small", action="store_true", help="Use only the first 3 fictional emails to reduce quota usage")
    args = parser.parse_args()
    print("Simulating Gemini outage; Groq responses are LIVE.", flush=True)
    inbox = agent.read_inbox()
    if args.small:
        inbox = inbox[:3]
    print(f"Test inbox size: {len(inbox)}", flush=True)
    with patch.dict(os.environ, {"LLM_PROVIDER": "auto"}), patch.object(
        llm, "_gemini", side_effect=ConnectionError("Simulated outage")
    ), patch.object(agent, "read_inbox", return_value=inbox):
        result = run_agent(
            "What do I need to do today from my inbox?", on_event=print_event
        )
    print(f"\nStatus: {result['status']} | Decisions: {result['steps']}")
    print(f"Labels: {len(result['labels'])} | Deadline checks: {len(result['deadlines'])}")
    print(f"Drafts: {len(result['drafts'])}")
    if result["status"] != "complete":
        print(f"Stop reason: {result.get('stop_reason')}")
        print(f"Unfinished work: {result['pending']}")
        return 1
    if any(draft["status"] != "pending" for draft in result["drafts"].values()):
        print("FAIL: A draft did not stay pending.")
        return 1
    print("PASS: Groq completed the agent run; all drafts are pending. Nothing sent.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
