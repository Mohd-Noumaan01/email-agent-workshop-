# Smart Inbox

Smart Inbox is Team C's workshop demo for Techzone Academy. It reads a fictional student inbox, labels messages, extracts deadlines and required actions, and prepares replies for review. It finishes with a short list of what the student needs to do today.

Reply approval is a local simulation. A draft stays pending until the user clicks **Approve**. The app displays **Sent (simulated)** after approval. The demo uses fictional emails and local session state.

## Build status

The four tools, terminal agent loop and shared Gemini/Groq helper are implemented. The controller chooses batch tool calls, Python checks inputs and coverage, and every decision counts toward the maximum of 10. Drafts remain pending; the approval UI is still to be connected. The Streamlit launch command below applies once `app.py` is available.

## Run the demo on Windows

From the repository root in PowerShell, set up the environment once:

```powershell
cd email_agent
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Set `GEMINI_API_KEY` and `GEMINI_MODEL` in `.env` using the key and model verified by the team. To enable backup, also set `GROQ_API_KEY` and `GROQ_MODEL` (tested model: `openai/gpt-oss-20b`). Keep `.env` out of Git. Do not overwrite an existing `.env` when updating the repo.

`LLM_PROVIDER=auto` (default) tries Gemini first, then Groq if Gemini requests fail or return invalid structured output. This applies to the controller, classification, deadlines and drafts. Each provider has at most two attempts per request, with 30-second request timeouts (retry waits are additional). The controller receives compact state; semantic tools still receive the full selected emails. If neither succeeds, the agent stops with partial results and a safe error message. Keys and raw SDK errors are never logged. There is no automatic sending. Provider quotas still apply: repeated runs can return HTTP 429 even with fallback.

Set `LLM_PROVIDER=gemini` or `LLM_PROVIDER=groq` to use only that provider. Only Groq models supporting strict JSON-schema outputs work with this helper. Provider selection can also be overridden for one PowerShell session without changing keys:

```powershell
$env:LLM_PROVIDER = "groq"
.\email_agent\.venv\Scripts\python.exe -u email_agent/agent.py
Remove-Item Env:LLM_PROVIDER
```

Live fallback diagnostic (from the repo root):

```powershell
.\email_agent\.venv\Scripts\python.exe -u email_agent/check_fallback.py
```

This diagnostic simulates a Gemini outage locally and makes actual Groq requests using the fictional inbox; the normal agent does not simulate outages. To test each provider independently, use `check_gemini.py` if present or `check_groq.py`.

Add `--small` to `check_fallback.py` to test the whole flow on the first three emails with less quota usage. A 15-email run may require more provider quota. Strict JSON schemas enforce structure, but email IDs and coverage are still checked locally; invalid tool output cannot be marked complete.

After setup, launch from `email_agent`:

```powershell
.venv\Scripts\python.exe -m streamlit run app.py
```

Run the terminal agent from `email_agent` after setup:

```powershell
.venv\Scripts\python.exe -u agent.py
```

From the repository root, use:

```powershell
.\email_agent\.venv\Scripts\python.exe -u email_agent/agent.py
```

It prints the actual decision/action/observation log, task groups, and pending drafts. API/network failures return partial results and unfinished work instead of claiming completion. A completed analysis does not mean any reply was sent.

For Streamlit integration, call `run_agent(goal, on_event=callback)` from `agent.py`. It returns a dict with `emails`, `labels`, `deadlines`, `drafts`, `tasks`, `events`, `pending`, `status`, and `steps`. Store the returned state in Streamlit session state. Approval must be handled separately for the exact draft version; the agent has no send or approval tool.

Offline loop checks (no API calls), from the repository root:

```powershell
.\email_agent\.venv\Scripts\python.exe -m unittest discover -s email_agent -p "test_*.py"
```

## How it works

1. Start with the goal **“What do I need to do today from my inbox?”**
2. The agent reads `inbox.json` and chooses which tool to call and which emails to process next. Each email receives one label (Urgent, Placement, College, or Spam) and a separate priority.
3. The agent checks deadlines, records required actions, and drafts replies where needed. Relative dates such as “today” are interpreted using the email's received date. Ambiguous deadlines are flagged for review.
4. Streamlit shows the inbox, activity log, pending drafts, and today's to-do list. The list can be ready while drafts await approval. Approval updates only the selected draft and keeps the rest of the run visible.

The agent keeps its results in memory and makes up to **10 decisions**. The semantic tools can process batches so all 15 emails fit within that limit. The activity log shows a short decision summary, the tool and email IDs selected, and the observed result. If the run stops early, it shows the results collected and identifies what remains unfinished.

## Tools

| Tool | Purpose |
| --- | --- |
| `read_inbox()` | Load and validate the mock inbox. |
| `classify_email(emails)` | Assign a label and priority, and flag messages that need a reply. |
| `extract_deadline(emails)` | Identify the deadline and required action for each selected email. |
| `draft_reply(emails)` | Prepare pending replies for the selected emails. |

## Demo data and checks

`inbox.json` contains 15 fictional emails. Each record has `id`, `sender`, `subject`, `received_at`, and `body`. Keep expected labels, deadlines, actions, and reply flags in `expected_results.json`. Use **4 December 2026 at 10:00 AM IST** as the demo clock for the sample inbox.

- **Assignment due today**. Resolve “today” from the received timestamp, extract the deadline, and show the task in today's list.
- **Recruiter asks for availability**. Draft a reply without guessing the student's availability. Verify that the draft stays pending until approval and that approving it records one simulated send for that draft.
- **Spam with urgent wording**. Label the message Spam and leave it out of the action list.
- **Full and changed inboxes**. Check results against the answer key, change a deadline and verify that the list reflects it, and confirm the run stays within 10 decisions.

## Team and handoff

| Member | Responsibility |
| --- | --- |
| Sayeeda | Mock inbox, answer key, and Streamlit page. |
| Nouman | Inbox loading and classification. Builds the agent loop with Zakki. |
| Zakki | Deadline extraction and reply drafting. Builds the agent loop with Nouman. |

Everyone tests the integrated run, rehearses the demo, and prepares a **1–2 minute** backup recording. The final handoff is **4 December 2026 at 4:00 PM IST** and includes working code in `email_agent/`, a one-command launch after setup, this README, and the recording.
