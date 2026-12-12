import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from rebeca.runtime import LocalRuntime
from rebeca.storage import MemoryStore, StorageError
from rebeca.templates import initialize


def event(event_id="one"):
    return {"event_id": event_id, "canvas_id": "local", "button_id": "greet-button", "inputs": {}}


class PersistenceTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        initialize(self.root / "app")
        self.path = self.root / "app/rebeca.yaml"
        self.path.write_text((Path(__file__).parent / "fixtures/single-action.yaml").read_text())
        self.db = self.root / "state.sqlite3"

    def test_state_and_deduplication_survive_restart(self):
        with LocalRuntime(self.path, state_db=self.db) as runtime:
            runtime.dispatch(event())
        with LocalRuntime(self.path, state_db=self.db) as runtime:
            self.assertEqual(runtime.snapshot()["state"], {"clicks": 1})
            self.assertTrue(runtime.dispatch(event())["duplicate"])
            self.assertEqual(runtime.dispatch(event("two"))["state"], {"clicks": 2})

    def test_database_has_only_one_runtime_owner(self):
        with LocalRuntime(self.path, state_db=self.db):
            with self.assertRaisesRegex(StorageError, "already owned"):
                LocalRuntime(self.path, state_db=self.db)
        with LocalRuntime(self.path, state_db=self.db):
            pass

    def test_rejects_different_app_and_changed_definition(self):
        with LocalRuntime(self.path, state_db=self.db):
            pass
        initialize(self.root / "other")
        with self.assertRaisesRegex(StorageError, "different app"):
            LocalRuntime(self.root / "other/rebeca.yaml", state_db=self.db)
        self.path.write_text(self.path.read_text().replace("Ready to run.", "Changed."))
        with self.assertRaisesRegex(StorageError, "different app"):
            LocalRuntime(self.path, state_db=self.db)

    def test_completed_job_survives_restart(self):
        (self.path.parent / "actions.py").write_text(
            "def greet(ctx): return ctx.submit('background')\ndef background(ctx): return ctx.update(status='done')\n"
        )
        with LocalRuntime(self.path, state_db=self.db) as runtime:
            submitted = runtime.dispatch(event())
            runtime.wait_jobs()
        with LocalRuntime(self.path, state_db=self.db) as runtime:
            self.assertEqual(runtime.snapshot()["jobs"][0]["phase"], "completed")
            self.assertEqual(runtime.dispatch(event())["job_id"], submitted["job_id"])
            self.assertEqual(runtime.snapshot()["canvas"]["blocks"][0]["value"], "done")

    def test_real_process_crash_marks_job_interrupted_without_rerun(self):
        (self.path.parent / "actions.py").write_text(
            "def greet(ctx): return ctx.submit('background')\ndef background(ctx): return ctx.update(status='done')\n"
        )
        ready = self.root / "ready"
        code = """
import sys, time, threading
from pathlib import Path
from rebeca.runtime import LocalRuntime
r = LocalRuntime(Path(sys.argv[1]), state_db=Path(sys.argv[2]))
execute = r._execute
def slow(handler, context):
    if handler == 'background':
        threading.Event().wait(30)
    return execute(handler, context)
r._execute = slow
response = r.dispatch({'event_id':'one', 'canvas_id':'local', 'button_id':'greet-button', 'inputs':{}})
while r.snapshot()['jobs'][0]['phase'] != 'running': time.sleep(.01)
Path(sys.argv[3]).write_text(response['job_id'])
time.sleep(30)
"""
        process = subprocess.Popen(
            [sys.executable, "-c", code, str(self.path), str(self.db), str(ready)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        try:
            deadline = time.monotonic() + 5
            while not ready.exists() and time.monotonic() < deadline and process.poll() is None:
                time.sleep(0.01)
            self.assertTrue(ready.exists(), "Child runtime did not reach running state")
        finally:
            process.kill()
            process.communicate(timeout=5)
        with LocalRuntime(self.path, state_db=self.db) as runtime:
            job = runtime.snapshot()["jobs"][0]
            self.assertEqual(job["phase"], "interrupted")
            self.assertEqual(job["id"], ready.read_text())
            self.assertTrue(runtime.dispatch(event())["duplicate"])
            self.assertEqual(len(runtime.snapshot()["jobs"]), 1)
            runtime.wait_jobs()

    def test_failed_checkpoint_rolls_back_memory_and_event_record(self):
        class FailingStore(MemoryStore):
            fail = False

            def save(self, value):
                if self.fail:
                    raise StorageError("Disk unavailable")
                super().save(value)

        store = FailingStore()
        with LocalRuntime(self.path, store=store) as runtime:
            store.fail = True
            with self.assertRaisesRegex(StorageError, "Disk unavailable"):
                runtime.dispatch(event())
            self.assertEqual(runtime.snapshot()["state"], {})
            store.fail = False
            self.assertFalse(runtime.dispatch(event())["duplicate"])

    def test_job_does_not_execute_when_running_checkpoint_fails(self):
        class FailingStore(MemoryStore):
            def save(self, value):
                if any(j["phase"] == "running" for j in value["jobs"].values()):
                    raise StorageError("Cannot record running job")
                super().save(value)

        (self.path.parent / "actions.py").write_text(
            "from pathlib import Path\ndef greet(ctx): return ctx.submit('background')\ndef background(ctx):\n    Path('executed').touch()\n    return ctx.update(status='done')\n"
        )
        with LocalRuntime(self.path, store=FailingStore()) as runtime:
            runtime.dispatch(event())
            runtime.wait_jobs()
            self.assertEqual(runtime.snapshot()["jobs"][0]["phase"], "failed")
            self.assertFalse((self.path.parent / "executed").exists())
