"""Run offline: python -m unittest discover -s email_agent -p test_agent.py"""
import unittest
from unittest.mock import patch

import agent


def decision(tool, ids=()):
    return agent.AgentDecision(tool=tool, email_ids=list(ids), reason="Test decision")


class AgentLoopTests(unittest.TestCase):
    def setUp(self):
        self.emails = [
            {"id": "E01", "sender": "hr@example.com"},
            {"id": "E02", "sender": "spam@example.com"},
        ]
        self.labels = [
            {"id": "E01", "label": "placement", "reply_needed": True},
            {"id": "E02", "label": "spam", "reply_needed": False},
        ]
        self.deadlines = [{
            "id": "E01", "deadline": "2026-12-04T14:00:00+05:30",
            "required_action": "Reply to HR", "needs_review": False,
            "deadline_text": "today by 2 PM",
        }]
        self.drafts = [{
            "id": "E01", "subject": "Re: Interview", "body": "My slots: [slots]",
            "missing_information": ["Two available slots"],
            "status": "sent",  # Controller must force even this back to pending.
        }]

    def run_mock(self, decisions, **kwargs):
        with patch.object(agent, "choose_next_action", side_effect=decisions), \
             patch.object(agent, "read_inbox", return_value=self.emails), \
             patch.object(agent, "classify_email", return_value=self.labels), \
             patch.object(agent, "extract_deadline", return_value=self.deadlines), \
             patch.object(agent, "draft_reply", return_value=self.drafts):
            return agent.run_agent("Inbox goal", **kwargs)

    def test_full_run_and_pending_approval(self):
        result = self.run_mock([
            decision("read_inbox"), decision("classify_email", ["E01", "E02"]),
            decision("extract_deadline", ["E01"]), decision("draft_reply", ["E01"]),
            decision("finish"),
        ])
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["steps"], 5)
        self.assertFalse(any(result["pending"].values()))
        self.assertEqual(result["drafts"]["E01"]["status"], "pending")
        self.assertTrue(result["drafts"]["E01"]["needs_user_input"])
        self.assertEqual(result["drafts"]["E01"]["recipient"], "hr@example.com")
        self.assertEqual(result["tasks"]["due_today"][0]["id"], "E01")

    def test_model_can_choose_drafts_before_deadlines(self):
        result = self.run_mock([
            decision("read_inbox"), decision("classify_email", ["E01", "E02"]),
            decision("draft_reply", ["E01"]), decision("extract_deadline", ["E01"]),
            decision("finish"),
        ])
        self.assertEqual(result["status"], "complete")

    def test_invalid_selection_and_early_finish_preserve_pending(self):
        result = self.run_mock([
            decision("read_inbox"), decision("finish"),
            decision("classify_email", ["UNKNOWN"]),
            decision("classify_email", ["E01", "E01"]),
        ], max_steps=4)
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["pending"]["classify_email"], ["E01", "E02"])
        self.assertEqual(len(result["events"]), 4)

    def test_no_spam_draft_and_no_duplicate_work(self):
        result = self.run_mock([
            decision("read_inbox"), decision("classify_email", ["E01", "E02"]),
            decision("draft_reply", ["E02"]), decision("classify_email", ["E01"]),
        ], max_steps=4)
        self.assertEqual(result["drafts"], {})
        self.assertEqual(len(result["labels"]), 2)
        self.assertIn("Eligible IDs", result["events"][-1]["observation"])

    def test_invalid_decisions_hit_ten_step_limit(self):
        result = self.run_mock([decision("finish")] * 10)
        self.assertEqual(result["steps"], 10)
        self.assertEqual(result["status"], "partial")
        with self.assertRaises(ValueError):
            agent.run_agent("goal", max_steps=11)

    def test_api_error_preserves_collected_state(self):
        result = self.run_mock([
            decision("read_inbox"), agent.errors.ServerError(503, {"error": {"message": "Busy"}}),
        ])
        self.assertEqual(result["status"], "partial")
        self.assertEqual(len(result["emails"]), 2)
        self.assertIn("503", result["stop_reason"])
        self.assertEqual(result["pending"]["classify_email"], ["E01", "E02"])

    def test_empty_inbox_can_finish_after_reading(self):
        self.emails = []
        result = self.run_mock([decision("read_inbox"), decision("finish")])
        self.assertEqual(result["status"], "complete")

    def test_date_grouping_without_inventing_times(self):
        memory = {"labels": {}, "deadlines": {}}
        examples = [
            ("A", "2026-12-03T18:00:00+05:30", False, "overdue"),
            ("B", "2026-12-04T09:00:00+05:30", False, "overdue"),
            ("C", "2026-12-04", False, "due_today"),
            ("D", "2026-12-05", False, "upcoming"),
            ("E", None, True, "needs_clarification"),
            ("F", "not-a-date", False, "needs_clarification"),
            ("G", "2026-12-04T05:00:00+00:00", False, "due_today"),
        ]
        for email_id, value, review, _ in examples:
            memory["labels"][email_id] = {"label": "college"}
            memory["deadlines"][email_id] = {
                "deadline": value, "required_action": "Task", "needs_review": review,
                "deadline_text": value,
            }
        groups = agent.build_task_list(memory)
        for email_id, _, _, section in examples:
            self.assertIn(email_id, [item["id"] for item in groups[section]])


if __name__ == "__main__":
    unittest.main()
