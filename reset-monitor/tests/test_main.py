import json
import time
import unittest
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from monitor import main as main_module
from monitor.notify import SmtpConfig

SMTP = SmtpConfig(host="smtp.test", port=465, user="u", password="p", mail_from="u@test", mail_to=["to@test"])


def make_item(
    item_id: str = "1",
    platform: str = "codex",
    text: str = "Resetting Codex quota for everyone!",
    ts: float | None = None,
    hint_kind: str = "",
    is_reply: bool = False,
) -> dict:
    return {
        "id": item_id,
        "platform": platform,
        "text": text,
        "url": f"https://x.com/example/status/{item_id}",
        "published_ts": time.time() if ts is None else ts,
        "hint_kind": hint_kind,
        "is_reply": is_reply,
        "source_key": "test",
    }


class MainTest(unittest.TestCase):
    def _run(
        self,
        argv: list[str],
        items: list[dict],
        ok: int = 1,
        total: int = 1,
        smtp: SmtpConfig | None = SMTP,
        initial_state: dict | None = None,
        send_error: Exception | None = None,
    ):
        with TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "state.json"
            if initial_state is not None:
                state_path.write_text(json.dumps(initial_state), encoding="utf-8")
            with ExitStack() as stack:
                stack.enter_context(mock.patch.object(main_module, "STATE_PATH", state_path))
                stack.enter_context(mock.patch.object(main_module, "fetch_all", return_value=(items, ok, total)))
                stack.enter_context(mock.patch.object(main_module, "translate_to_zh", return_value="中文译文"))
                send_mock = stack.enter_context(mock.patch.object(main_module, "send_email"))
                stack.enter_context(mock.patch.object(main_module, "smtp_config_from_env", return_value=smtp))
                print_mock = stack.enter_context(mock.patch("builtins.print"))
                if send_error is not None:
                    send_mock.side_effect = send_error
                code = main_module.main(argv)
            saved = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else None
        return code, send_mock, print_mock, saved

    def test_first_run_old_event_silently_baselined(self):
        item = make_item(ts=time.time() - 7200)
        code, send_mock, _, saved = self._run([], [item])
        self.assertEqual(code, 0)
        send_mock.assert_not_called()
        self.assertTrue(saved["initialized"])
        self.assertIn("codex:1", saved["seen"])

    def test_first_run_recent_event_alerts(self):
        item = make_item(ts=time.time() - 60)
        code, send_mock, _, saved = self._run([], [item])
        self.assertEqual(code, 0)
        send_mock.assert_called_once()
        subject = send_mock.call_args.args[1]
        self.assertIn("已确认重置", subject)
        self.assertIn("codex:1", saved["seen"])

    def test_seen_event_not_repeated(self):
        item = make_item(ts=time.time() - 60)
        state = {"version": 1, "initialized": True, "seen": {"codex:1": time.time()}}
        code, send_mock, _, _ = self._run([], [item], initial_state=state)
        self.assertEqual(code, 0)
        send_mock.assert_not_called()

    def test_new_event_after_baseline_sent(self):
        old = make_item("1", ts=time.time() - 7200)
        new = make_item(
            "2",
            text="OK fine. Reset landing tomorrow by 4pm PST.",
            ts=time.time() - 30,
        )
        state = {"version": 1, "initialized": True, "seen": {"codex:1": time.time()}}
        code, send_mock, _, saved = self._run([], [old, new], initial_state=state)
        self.assertEqual(code, 0)
        send_mock.assert_called_once()
        subject = send_mock.call_args.args[1]
        self.assertIn("官方预告", subject)
        self.assertIn("codex:2", saved["seen"])

    def test_dry_run_does_not_send_or_save(self):
        item = make_item(ts=time.time() - 60)
        code, send_mock, print_mock, saved = self._run(["--dry-run"], [item])
        self.assertEqual(code, 0)
        send_mock.assert_not_called()
        self.assertIsNone(saved)
        print_mock.assert_called_once()

    def test_missing_smtp_returns_3_and_does_not_save(self):
        item = make_item(ts=time.time() - 60)
        code, send_mock, _, saved = self._run([], [item], smtp=None)
        self.assertEqual(code, 3)
        send_mock.assert_not_called()
        self.assertIsNone(saved)

    def test_delivery_failure_returns_1_and_does_not_save(self):
        item = make_item(ts=time.time() - 60)
        code, _, _, saved = self._run([], [item], send_error=RuntimeError("smtp down"))
        self.assertEqual(code, 1)
        self.assertIsNone(saved)

    def test_no_source_reachable_returns_2(self):
        code, send_mock, _, saved = self._run([], [], ok=0, total=3)
        self.assertEqual(code, 2)
        send_mock.assert_not_called()
        self.assertIsNone(saved)

    def test_no_items_still_initializes_state(self):
        code, send_mock, _, saved = self._run([], [])
        self.assertEqual(code, 0)
        send_mock.assert_not_called()
        self.assertTrue(saved["initialized"])

    def test_no_change_run_does_not_rewrite_state(self):
        item = make_item(ts=time.time() - 60)
        with TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "state.json"
            initial = {"version": 1, "initialized": True, "seen": {"codex:1": time.time()}}
            state_path.write_text(json.dumps(initial), encoding="utf-8")
            before = state_path.read_text(encoding="utf-8")
            with ExitStack() as stack:
                stack.enter_context(mock.patch.object(main_module, "STATE_PATH", state_path))
                stack.enter_context(mock.patch.object(main_module, "fetch_all", return_value=([item], 1, 1)))
                stack.enter_context(mock.patch.object(main_module, "translate_to_zh", return_value="中文译文"))
                stack.enter_context(mock.patch.object(main_module, "send_email"))
                stack.enter_context(mock.patch.object(main_module, "smtp_config_from_env", return_value=SMTP))
                stack.enter_context(mock.patch("builtins.print"))
                code = main_module.main([])
            self.assertEqual(code, 0)
            self.assertEqual(state_path.read_text(encoding="utf-8"), before)
            self.assertFalse((Path(tmp) / ".changed").exists())

    def test_dedupe_items_merges_hint_kind(self):
        first = make_item("1", text="neutral wording")
        second = make_item("1", text="neutral wording", hint_kind="planned")
        result = main_module.dedupe_items([first, second])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["hint_kind"], "planned")

    def test_reply_announcement_is_alerted(self):
        reply = make_item(
            "9",
            text="@someone yep, reset has been processed. Enjoy the weekend.",
            ts=time.time() - 60,
            is_reply=True,
        )
        code, send_mock, _, saved = self._run([], [reply])
        self.assertEqual(code, 0)
        send_mock.assert_called_once()
        self.assertIn("已确认重置", send_mock.call_args.args[1])
        self.assertIn("codex:9", saved["seen"])

    def test_alert_email_includes_translation(self):
        item = make_item(ts=time.time() - 60)
        code, send_mock, _, _ = self._run([], [item])
        self.assertEqual(code, 0)
        send_mock.assert_called_once()
        self.assertIn("中文译文", send_mock.call_args.args[3])


if __name__ == "__main__":
    unittest.main()
