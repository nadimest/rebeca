import json
import re
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from rebeca.devtools import create_server
from rebeca.runtime import ActionError, LocalRuntime
from rebeca.templates import ACTION, DEFINITION, initialize

ROOT = Path(__file__).resolve().parents[1]


def event(event_id="one", canvas_id="local", button_id="greet-button", inputs=None):
    return dict(event_id=event_id, canvas_id=canvas_id, button_id=button_id, inputs=inputs or {})


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "rebeca.yaml"
        self.path.write_text(DEFINITION)
        (self.path.parent / "actions.py").write_text(ACTION)

    def test_replay_and_canvas_isolation(self):
        runtime = LocalRuntime(self.path)
        first = runtime.dispatch(event())
        second = runtime.dispatch(event())
        self.assertEqual(first["state"], {"clicks": 1})
        self.assertTrue(second["duplicate"])
        self.assertEqual(runtime.dispatch(event("two"))["state"], {"clicks": 2})
        self.assertEqual(runtime.dispatch(event(canvas_id="other"))["state"], {"clicks": 1})
        with self.assertRaises(ActionError):
            runtime.dispatch(event(button_id="changed"))

    def test_failed_action_does_not_commit_and_can_retry(self):
        (self.path.parent / "actions.py").write_text(
            "def greet(ctx):\n    ctx.state['bad'] = 1\n    raise ValueError('broken')\n"
        )
        runtime = LocalRuntime(self.path)
        with self.assertRaisesRegex(ActionError, "broken"):
            runtime.dispatch(event())
        self.assertEqual(runtime.snapshot()["state"], {})
        (self.path.parent / "actions.py").write_text(ACTION)
        self.assertEqual(runtime.dispatch(event())["state"], {"clicks": 1})

    def test_timeout(self):
        (self.path.parent / "actions.py").write_text(
            "import time\ndef greet(ctx):\n    time.sleep(10)\n"
        )
        with self.assertRaisesRegex(ActionError, "exceeded"):
            LocalRuntime(self.path, timeout=0.2).dispatch(event())

    def test_invalid_update_rejected(self):
        (self.path.parent / "actions.py").write_text("def greet(ctx): return {'missing': 'text'}")
        with self.assertRaisesRegex(ActionError, "text updates"):
            LocalRuntime(self.path).dispatch(event())

    def test_async_plate_example_and_input_validation(self):
        runtime = LocalRuntime(ROOT / "examples/plate-analysis/rebeca.yaml")
        with self.assertRaisesRegex(ActionError, "Choose a plate"):
            runtime.dispatch(event(button_id="run"))
        with self.assertRaisesRegex(ActionError, "Invalid selection"):
            runtime.dispatch(event(button_id="run", inputs={"analysis": "unsupported"}))
        result = runtime.dispatch(
            event(button_id="run", inputs={"plate": "plt_fake", "analysis": "Summary"})
        )
        self.assertIn("job_id", result)
        runtime.wait_jobs()
        snapshot = runtime.snapshot()
        self.assertIn("no external API", snapshot["jobs"][0]["logs"])
        self.assertEqual(snapshot["jobs"][0]["phase"], "completed")
        self.assertIn("plt_fake", snapshot["canvas"]["blocks"][-1]["value"])

    def test_job_failure_and_duplicate_submission(self):
        runtime = LocalRuntime(ROOT / "examples/plate-analysis/rebeca.yaml")
        request = event(
            button_id="run", inputs={"plate": "plt_fake", "analysis": "Simulate failure"}
        )
        first = runtime.dispatch(request)
        replay = runtime.dispatch(request)
        self.assertEqual(first["job_id"], replay["job_id"])
        self.assertTrue(replay["duplicate"])
        with self.assertRaisesRegex(ActionError, "active job"):
            runtime.dispatch({**request, "event_id": "another"})
        runtime.wait_jobs()
        snapshot = runtime.snapshot()
        self.assertEqual(len(snapshot["jobs"]), 1)
        self.assertEqual(snapshot["jobs"][0]["phase"], "failed")
        self.assertIn("service unavailable", snapshot["canvas"]["blocks"][-1]["value"])

    def test_job_timeout_and_state_mutation(self):
        self.path.write_text((ROOT / "tests/fixtures/single-action.yaml").read_text())
        (self.path.parent / "actions.py").write_text(
            "def greet(ctx): return ctx.submit('background')\ndef background(ctx):\n    ctx.state['bad'] = 1\n    return ctx.update(status='done')\n"
        )
        runtime = LocalRuntime(self.path)
        runtime.dispatch(event())
        runtime.wait_jobs()
        self.assertEqual(runtime.snapshot()["state"], {})
        self.assertIn("may not mutate", runtime.snapshot()["jobs"][0]["error"])
        (self.path.parent / "actions.py").write_text(
            "import time\ndef greet(ctx): return ctx.submit('background')\ndef background(ctx): time.sleep(10)\n"
        )
        runtime = LocalRuntime(self.path, timeout=0.2)
        runtime.dispatch(event())
        runtime.wait_jobs()
        self.assertIn("exceeded", runtime.snapshot()["jobs"][0]["error"])

    def test_init_refuses_overwrite(self):
        target = self.path.parent / "new-app"
        initialize(target)
        (target / "actions.py").write_text("custom")
        with self.assertRaises(FileExistsError):
            initialize(target)
        self.assertEqual((target / "actions.py").read_text(), "custom")

    def test_preview_http_roundtrip_and_cross_origin_rejection(self):
        server = create_server(self.path, port=0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}"
            with urlopen(base) as response:
                page = response.read().decode()
            token = re.search(r'const token=("[^"]+")', page).group(1)
            headers = {"X-Rebeca-Token": json.loads(token), "Content-Type": "application/json"}
            with urlopen(
                Request(base + "/api/event", data=json.dumps(event()).encode(), headers=headers)
            ) as response:
                self.assertEqual(json.load(response)["state"], {"clicks": 1})
            with self.assertRaises(HTTPError) as denied:
                urlopen(
                    Request(
                        base + "/api/event",
                        data=json.dumps(event()).encode(),
                        headers={**headers, "Origin": "https://foreign.example"},
                    )
                )
            self.assertEqual(denied.exception.code, 403)
            with self.assertRaises(HTTPError) as no_token:
                urlopen(base + "/api/snapshot")
            self.assertEqual(no_token.exception.code, 403)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()
