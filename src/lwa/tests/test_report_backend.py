import unittest

from report_corrector.agents import ai_backend


class _Response:
    def __init__(self, text):
        self.text = text


class _Models:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.models = []

    def generate_content(self, *, model, contents, config):
        self.models.append(model)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return _Response(outcome)


class _Client:
    def __init__(self, outcomes):
        self.models = _Models(outcomes)
        self.closed = False

    def close(self):
        self.closed = True


class ReportBackendSelection(unittest.TestCase):
    def tearDown(self):
        ai_backend.configure(ai_mode="local")

    def test_online_requires_a_report_specific_key(self):
        with self.assertRaises(ai_backend.BackendError):
            ai_backend.configure(ai_mode="online", api_key="")

    def test_auto_uses_gemini_with_a_key_and_local_without_one(self):
        ai_backend.configure(ai_mode="auto", api_key="secret")
        self.assertEqual(ai_backend.active_backend(), "gemini")
        ai_backend.configure(ai_mode="auto", api_key="")
        self.assertEqual(ai_backend.active_backend(), "lwa")

    def test_small_tasks_try_lite_then_every_big_model(self):
        self.assertEqual(ai_backend.models_for_task("small"), [
            "gemini-3.5-flash-lite",
            "gemini-3.6-flash",
            "gemini-3.5-flash",
            "gemini-3-flash-preview",
            "gemini-2.5-flash",
        ])


class ReportGeminiFallback(unittest.TestCase):
    def tearDown(self):
        ai_backend.configure(ai_mode="local")

    def test_a_missing_model_falls_through_without_losing_the_answer(self):
        client = _Client([RuntimeError("404 model not found"), " corrected "])
        ai_backend.configure(ai_mode="online", api_key="secret",
                             client_factory=lambda _key: client,
                             throttle=lambda _on_wait=None: True)
        answer = ai_backend.generate("system", "input", task="big")
        self.assertEqual(answer, "corrected")
        self.assertEqual(client.models.models[:2], [
            "gemini-3.6-flash", "gemini-3.5-flash"])
        self.assertTrue(client.closed)

    def test_two_rate_limit_failures_move_to_the_next_model(self):
        client = _Client([
            RuntimeError("429 RESOURCE_EXHAUSTED"),
            RuntimeError("429 RESOURCE_EXHAUSTED"),
            "ok",
        ])
        sleeps = []
        ai_backend.configure(ai_mode="online", api_key="secret",
                             client_factory=lambda _key: client,
                             throttle=lambda _on_wait=None: True,
                             sleeper=sleeps.append)
        self.assertEqual(ai_backend.generate("system", "input"), "ok")
        self.assertEqual(client.models.models[:3], [
            "gemini-3.6-flash", "gemini-3.6-flash", "gemini-3.5-flash"])
        self.assertEqual(sleeps, [20.0])


if __name__ == "__main__":
    unittest.main()
