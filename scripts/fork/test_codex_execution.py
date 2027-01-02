import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

spec = importlib.util.spec_from_file_location("observer", Path(__file__).with_name("codex-execution.py"))
observer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(observer)


class TestCodexExecution(unittest.TestCase):
    def setUp(self):
        self.stamp = [1, 2, 3, 4]
        self.client = observer.Observer(SimpleNamespace(original=self.stamp, intact=lambda: True))
        self.client.response({"method": "account/updated"})
        self.client.request({"method": "thread/resume", "id": 1})
        self.client.response({"id": 1, "result": {"thread": {"id": "s"}, "modelProvider": "openai"}})
        self.client.request({"method": "turn/start", "id": 2, "params": {"threadId": "s"}})
        self.client.response({"id": 2, "result": {"turn": {"id": "t", "status": "inProgress"}}})

    def confirmed(self):
        return self.client.request({"method": observer.METHOD, "id": 3, "params": {
            "threadId": "s", "turnId": "t", "stamp": self.stamp,
        }})["result"]["confirmed"]

    def usage(self, turn="t", count=10):
        self.client.response({"method": "thread/tokenUsage/updated", "params": {
            "threadId": "s", "turnId": turn, "tokenUsage": {"last": {"totalTokens": count}},
        }})

    def test_usage_must_be_from_current_turn(self):
        self.assertFalse(self.confirmed())
        self.usage("old")
        self.usage(count=0)
        self.assertFalse(self.confirmed())
        self.usage()
        self.assertTrue(self.confirmed())
        self.client.response({"method": "turn/completed", "params": {"threadId": "s"}})
        self.usage()
        self.assertFalse(self.confirmed())

    def test_switch_permanently_revokes(self):
        self.usage()
        self.assertTrue(self.confirmed())
        self.client.response({"method": "account/updated"})
        self.client.response({"method": "account/updated"})
        self.assertFalse(self.confirmed())

    def test_gateway_thread_cannot_qualify(self):
        self.client.request({"method": "thread/resume", "id": 4})
        self.client.response({"id": 4, "result": {"thread": {"id": "s"}, "modelProvider": "custom"}})
        self.usage()
        self.assertFalse(self.confirmed())

    @unittest.skipUnless(sys.platform == "linux", "Linux execution host")
    def test_switched_account_requires_new_process_and_new_metered_turn(self):
        import os

        with tempfile.TemporaryDirectory() as dirname:
            home = Path(dirname)
            def sign_in(account):
                path = home / "auth.json"
                path.write_text(json.dumps({"auth_mode": "chatgpt", "tokens": {"account_id": account}}))
                login = observer.LoginFile(home)
                self.addCleanup(os.close, login.fd)
                return login

            state = {"id": 6, "method": observer.LOGIN_STATE}
            first = sign_in("a")
            self.client.home, self.client.login, self.stamp = home, first, first.original
            self.usage()
            self.assertTrue(self.confirmed())
            second = sign_in("b")
            self.assertFalse(self.confirmed())
            self.assertEqual(self.client.request(state)["result"], {"restartRequired": False, "loginIntact": False})
            self.client.response({"method": "turn/completed", "params": {"threadId": "s"}})
            self.assertEqual(self.client.request(state)["result"], {"restartRequired": True, "loginIntact": False})
            old = self.client
            self.client = observer.Observer(second, home)
            self.assertEqual(self.client.request(state)["result"], {"restartRequired": False, "loginIntact": True})
            self.client.request({"method": "thread/start", "id": 7})
            self.client.response({"id": 7, "result": {"thread": {"id": "s"}, "modelProvider": "openai"}})
            self.client.request({"method": "turn/start", "id": 8, "params": {"threadId": "s"}})
            self.client.response({"id": 8, "result": {"turn": {"id": "t", "status": "inProgress"}}})
            self.stamp = second.original
            self.assertFalse(self.confirmed())
            self.usage()
            self.assertTrue(self.confirmed())
            self.stamp = first.original
            self.assertFalse(self.confirmed())
            self.assertTrue(old.revoked)

    @unittest.skipUnless(sys.platform == "linux", "Linux execution host")
    def test_silent_a_b_a_is_revoked(self):
        import os
        with tempfile.TemporaryDirectory() as home:
            path = Path(home) / "auth.json"
            original = json.dumps({"auth_mode": "chatgpt", "tokens": {"account_id": "a"}})
            path.write_text(original)
            watcher = observer.LoginFile(Path(home))
            self.addCleanup(os.close, watcher.fd)
            self.assertTrue(watcher.intact())
            path.write_text("{}")
            path.write_text(original)
            # Even restoring the original stamp cannot undo the observed writes.
            watcher.original = observer.stamp(path)
            self.assertFalse(watcher.intact())


if __name__ == "__main__":
    unittest.main()
