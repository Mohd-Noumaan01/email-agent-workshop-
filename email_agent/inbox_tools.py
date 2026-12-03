import json
from pathlib import Path


def read_inbox():
    inbox_path = Path(__file__).parent / "inbox.json"

    with inbox_path.open("r", encoding="utf-8") as file:
        emails = json.load(file)

    if not isinstance(emails, list):
        raise ValueError("Inbox mein emails ki list honi chahiye.")

    required_fields = {"id", "sender", "subject", "received_at", "body"}
    seen_ids = set()

    for index, email in enumerate(emails, start=1):
        if not isinstance(email, dict):
            raise ValueError(f"Email {index} ka format galat hai.")

        missing = required_fields - email.keys()

        if missing:
            raise ValueError(
                f"Email {index} mein fields missing hain: {sorted(missing)}"
            )

        for field in required_fields:
            if not isinstance(email[field], str) or not email[field].strip():
                raise ValueError(
                    f"Email {index}: '{field}' mein text hona chahiye."
                )

        if email["id"] in seen_ids:
            raise ValueError(f"Duplicate email ID: {email['id']}")

        seen_ids.add(email["id"])

    return emails


if __name__ == "__main__":
    inbox = read_inbox()

    print(f"Total emails: {len(inbox)}")

    for email in inbox:
        print(f"{email['id']} | {email['subject']}")