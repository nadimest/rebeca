"""Real child-process startup/restart on loopback, without upstream calls or compute."""

import json
import signal
import os
import socket
import tempfile
import time
import unittest
from pathlib import Path
from urllib.request import urlopen

from rebeca.onboarding import OnboardingService
from rebeca.service import Supervisor
from test_onboarding import SETUP


class ServiceProcessTests(unittest.TestCase):
    def test_service_discovers_connection_restarts_gateway_and_stops_children(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            def free_port():
                with socket.socket() as sock:
                    sock.bind(("127.0.0.1", 0))
                    return sock.getsockname()[1]

            ingress_port, panel_port = free_port(), free_port()
            while panel_port == ingress_port:
                panel_port = free_port()
            supervisor = Supervisor(
                root,
                "https://fixture.example.org",
                panel_port=panel_port,
                ingress_port=ingress_port,
            )
            # Child logs stay in the test's temporary directory, never in a receipt.
            import subprocess

            with (root / "processes.log").open("w") as log:
                supervisor.popen = lambda command, **kw: subprocess.Popen(
                    command, stdout=log, stderr=log, **kw
                )
                children = []
                try:
                    service = OnboardingService(root)
                    service.save(
                        "lab", {k: v for k, v in SETUP.items() if not k.startswith("client_")}
                    )
                    deadline = time.monotonic() + 15
                    while time.monotonic() < deadline:
                        supervisor.tick()
                        try:
                            with urlopen(
                                f"http://127.0.0.1:{panel_port}/", timeout=0.5
                            ) as response:
                                self.assertEqual(response.status, 200)
                            with urlopen(
                                f"http://127.0.0.1:{ingress_port}/webhook/lab/health", timeout=0.5
                            ) as response:
                                self.assertEqual(
                                    json.load(response),
                                    {"endpoint_id": service.read("lab")["endpoint_id"]},
                                )
                            break
                        except OSError:
                            time.sleep(0.1)
                    else:
                        self.fail((root / "processes.log").read_text())
                    self.assertNotIn("worker:lab", supervisor.children)
                    service.save("lab", {**SETUP, "expected_version": 1})
                    supervisor.tick()
                    child = supervisor.children["worker:lab"]
                    time.sleep(0.5)
                    self.assertIsNone(child.poll(), (root / "processes.log").read_text())
                    old = supervisor.children["gateway"]
                    os.kill(old.pid, signal.SIGKILL)
                    old.wait(timeout=5)
                    supervisor.tick()
                    self.assertNotIn("gateway", supervisor.children)
                    time.sleep(2.1)
                    supervisor.tick()
                    self.assertNotEqual(supervisor.children["gateway"].pid, old.pid)
                    children = list(supervisor.children.values())
                    self.assertFalse(
                        (root / "executions.sqlite3").exists()
                        and list((root / "releases").glob("*.json"))
                    )
                finally:
                    supervisor.stop()
                self.assertTrue(all(child.poll() is not None for child in children))
