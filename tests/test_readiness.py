import unittest
import urllib.error
from pathlib import Path
from threading import Event
from unittest.mock import call, patch

from luker_launcher.services.readiness import LukerReadinessMonitor
from luker_launcher.services.runtime import RuntimeSession


class ReadinessMonitorTests(unittest.TestCase):
    def setUp(self):
        self.session = RuntimeSession(1, Path("C:/Luker"), 123, 8123, True)
        self.current = self.session
        self.changes = []
        self.monitor = LukerReadinessMonitor(lambda: self.current, self.on_change)

    def on_change(self):
        session = self.current
        self.changes.append((session.generation, session.ready.is_set()) if session else None)

    def run_ticks(self, count):
        """每次轮询结束时记录就绪标志，用确定的轮次代替真实等待。"""
        states = []

        def tick(_interval):
            states.append(self.current.ready.is_set() if self.current else None)
            if len(states) == count:
                self.monitor.stop()

        with patch.object(self.monitor._stop_event, "wait", side_effect=tick):
            self.monitor._run()
        return states

    def test_requires_consecutive_successes_then_stops_probing(self):
        with patch.object(self.monitor, "_probe", side_effect=[True, False, True, True]) as probe:
            states = self.run_ticks(6)

        self.assertEqual(states, [False, False, False, True, True, True])
        self.assertEqual(probe.call_args_list, [call("http://127.0.0.1:8123")] * 4)
        self.assertEqual(self.changes, [(1, False), (1, True)])

    def test_stays_starting_when_probe_fails(self):
        with patch.object(self.monitor, "_probe", return_value=False):
            self.assertEqual(self.run_ticks(3), [False, False, False])
        self.assertEqual(self.changes, [(1, False)])

    def test_inflight_success_cannot_ready_replacement_with_same_pid_and_url(self):
        replacement = RuntimeSession(
            2, self.session.path, self.session.pid, self.session.port, True
        )
        calls = 0

        def probe(_url):
            nonlocal calls
            calls += 1
            if calls == 2:
                self.current = replacement
            return True

        with patch.object(self.monitor, "_probe", side_effect=probe):
            self.assertEqual(self.run_ticks(4), [False, False, False, True])
        self.assertFalse(self.session.ready.is_set())
        self.assertEqual(self.changes, [(1, False), (2, False), (2, True)])

    def test_inflight_response_after_process_exit_is_discarded(self):
        def probe(_url):
            self.current = None
            return True

        self.monitor = LukerReadinessMonitor(
            lambda: self.current, self.on_change, required_successes=1
        )
        with patch.object(self.monitor, "_probe", side_effect=probe):
            self.assertEqual(self.run_ticks(3), [None, None, None])
        self.assertFalse(self.session.ready.is_set())
        self.assertEqual(self.changes, [(1, False), None])

    def test_stop_during_probe_does_not_publish_ready(self):
        def probe(_url):
            self.monitor.stop()
            return True

        self.monitor = LukerReadinessMonitor(
            lambda: self.current, self.on_change, required_successes=1
        )
        with patch.object(self.monitor, "_probe", side_effect=probe):
            self.monitor._run()
        self.assertFalse(self.session.ready.is_set())
        self.assertEqual(self.changes, [(1, False)])

    def test_http_error_counts_as_ready(self):
        error = urllib.error.HTTPError("http://x", 503, "unavailable", None, None)
        with patch("luker_launcher.services.readiness.urllib.request.urlopen", side_effect=error):
            self.assertTrue(self.monitor._probe(self.session.url))

    def test_connection_error_is_not_ready(self):
        with patch(
            "luker_launcher.services.readiness.urllib.request.urlopen",
            side_effect=urllib.error.URLError("refused"),
        ):
            self.assertFalse(self.monitor._probe(self.session.url))

    def test_stop_terminates_thread(self):
        changed = Event()
        self.session.ready.set()
        monitor = LukerReadinessMonitor(lambda: self.current, changed.set)
        monitor.start()
        try:
            self.assertTrue(changed.wait(timeout=2))
            thread = monitor._thread
            monitor.start()
            self.assertIs(monitor._thread, thread)
        finally:
            monitor.stop()
        self.assertFalse(thread.is_alive())
        self.assertIsNone(monitor._thread)


if __name__ == "__main__":
    unittest.main()
