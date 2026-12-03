"""Offline checks for provider selection, fallback and validated output."""
import os
import unittest
from unittest.mock import MagicMock, patch

from pydantic import BaseModel, ValidationError
import llm
import agent


class Sample(BaseModel):
    text: str


CONFIG = {
    "GEMINI_API_KEY": "test-gemini-secret", "GEMINI_MODEL": "test-gemini",
    "GROQ_API_KEY": "test-groq-secret", "GROQ_MODEL": "test-groq",
}


class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.env_patch = patch.dict(os.environ, {"LLM_PROVIDER": "auto"})
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)
        self.config_patch = patch.object(llm, "dotenv_values", return_value=dict(CONFIG))
        self.config_patch.start()
        self.addCleanup(self.config_patch.stop)

    def test_gemini_success_does_not_call_backup(self):
        with patch.object(llm, "_gemini", return_value=Sample(text="ok")), \
             patch.object(llm, "_groq") as backup:
            self.assertEqual(llm.generate_structured("task", {}, Sample).text, "ok")
            backup.assert_not_called()

    def test_503_uses_backup(self):
        failure = agent.errors.ServerError(503, {"error": {"message": "Busy"}})
        with patch.object(llm, "_gemini", side_effect=failure), \
             patch.object(llm, "_groq", return_value=Sample(text="backup")) as backup:
            self.assertEqual(llm.generate_structured("task", {}, Sample).text, "backup")
            backup.assert_called_once()

    def test_both_providers_fail_without_leaking_secrets(self):
        with patch.object(llm, "_gemini", side_effect=RuntimeError("test-gemini-secret")), \
             patch.object(llm, "_groq", side_effect=RuntimeError("test-groq-secret")):
            with self.assertRaises(llm.LLMError) as caught:
                llm.generate_structured("task", {}, Sample)
            self.assertNotIn("secret", str(caught.exception))

    def test_explicit_groq_mode_skips_gemini(self):
        with patch.dict(os.environ, {"LLM_PROVIDER": "groq"}), \
             patch.object(llm, "_gemini") as primary, \
             patch.object(llm, "_groq", return_value=Sample(text="ok")):
            llm.generate_structured("task", {}, Sample)
            primary.assert_not_called()

    def test_missing_primary_can_use_configured_backup(self):
        config = {**CONFIG, "GEMINI_API_KEY": ""}
        with patch.object(llm, "dotenv_values", return_value=config), \
             patch.object(llm, "_gemini") as primary, \
             patch.object(llm, "_groq", return_value=Sample(text="ok")):
            llm.generate_structured("task", {}, Sample)
            primary.assert_not_called()

    def test_invalid_provider_selection_is_rejected(self):
        with patch.dict(os.environ, {"LLM_PROVIDER": "typo"}):
            with self.assertRaises(llm.LLMError):
                llm.generate_structured("task", {}, Sample)

    def test_groq_envelope_handles_lists_and_validates_records(self):
        response = MagicMock()
        response.choices[0].message.content = '{"result":[{"text":"ok"}]}'
        with patch.object(llm, "Groq") as sdk:
            request = sdk.return_value.__enter__.return_value.chat.completions.create
            request.return_value = response
            result = llm._groq(CONFIG, "task", {}, list[Sample])
            self.assertIsInstance(result[0], Sample)
            schema = request.call_args.kwargs["response_format"]["json_schema"]
            self.assertTrue(schema["strict"])
            self.assertFalse(schema["schema"]["additionalProperties"])
            self.assertFalse(schema["schema"]["$defs"]["Sample"]["additionalProperties"])
            response.choices[0].message.content = '{"result":[{"wrong":"field"}]}'
            with self.assertRaises(ValidationError):
                llm._groq(CONFIG, "task", {}, list[Sample])

    def test_llm_failure_stops_loop_and_preserves_loaded_inbox(self):
        first = agent.AgentDecision(tool="read_inbox", email_ids=[], reason="Read inbox")
        with patch.object(agent, "choose_next_action", side_effect=[first, llm.LLMError("Both providers failed")]), \
             patch.object(agent, "read_inbox", return_value=[{"id": "E01"}]):
            result = agent.run_agent("task")
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["steps"], 2)
        self.assertEqual(result["pending"]["classify_email"], ["E01"])
        self.assertIn("Both providers failed", result["stop_reason"])

    def test_controller_context_keeps_ids_but_does_not_repeat_bodies(self):
        state = {
            "inbox_loaded": True,
            "emails": [{"id": "E01", "subject": "Interview", "body": "long email body"}],
            "labels": {}, "deadlines": {}, "drafts": {}, "events": [],
        }
        context = agent.controller_context(state)
        self.assertNotIn("body", context["emails"][0])
        self.assertEqual(context["pending"]["classify_email"], ["E01"])
        self.assertEqual(state["emails"][0]["body"], "long email body")


if __name__ == "__main__":
    unittest.main()
