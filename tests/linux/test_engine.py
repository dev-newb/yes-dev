"""Run with system Python and python3-pyatspi. No browser or display required."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import watcher_linux as watcher


class ConsentTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        self.enterContext(patch.multiple(watcher, LOCK_PATH=folder / "engine.lock",
                                         LOG_PATH=folder / "test.log", DATA_DIR=folder))
        self.log = self.enterContext(patch.object(watcher, "log"))
        self.clock = self.enterContext(patch.object(watcher, "time"))
        self.clock.monotonic.return_value = 10
        self.clock.sleep.side_effect = self.advance
        self.alerts = []
        self.scan = self.enterContext(patch.object(watcher, "find_consent_alerts", return_value=self.alerts))
        self.enterContext(patch.object(watcher, "find_approve_button", side_effect=lambda host: host.button))
        self.engine = watcher.Engine(False, 60)

    def advance(self, seconds):
        self.clock.monotonic.return_value += seconds

    def alert(self, pid, path="/prompt"):
        host = Mock()
        host.getState.return_value.contains.return_value = True
        action = host.button.queryAction.return_value
        action.nActions = 1
        action.getName.return_value = "press"
        action.doAction.return_value = True
        self.alerts.append(((pid, path), host))
        return host, action.doAction

    def test_refused_action_is_not_a_dismissal(self):
        host, press = self.alert(1)
        press.return_value = False
        self.engine.tick(once=True)
        self.assertEqual(self.engine.count, 0)
        self.assertTrue(self.engine.failed)
        host.getState.assert_not_called()

    def test_bus_timeout_is_not_a_dismissal(self):
        host, _ = self.alert(1)
        host.getState.side_effect = TimeoutError()
        self.engine.tick(once=True)
        self.assertTrue(self.engine.failed)
        self.assertFalse(self.engine.pending)
        self.assertEqual(self.engine.count, 0)
        self.assertFalse(any("ACTION" in call.args for call in self.log.call_args_list))

    def test_pending_alert_does_not_delay_another_browser_with_same_path(self):
        host, first = self.alert(1)
        host.getState.return_value.contains.return_value = False
        _, second = self.alert(2)
        self.engine.tick()
        self.advance(.49)
        self.engine.tick()
        first.assert_not_called()
        self.advance(.15)
        self.engine.tick()
        first.assert_called_once()
        second.assert_called_once()
        self.engine.tick()
        self.assertEqual(self.engine.count, 1)
        self.assertEqual(len(self.engine.pending), 1)
        host.getState.return_value.contains.return_value = True
        self.engine.tick()
        self.engine.tick()
        self.assertEqual(self.engine.count, 2)
        first.assert_called_once()
        second.assert_called_once()

    def test_action_exception_does_not_skip_next_alert(self):
        _, first = self.alert(1)
        first.side_effect = TimeoutError()
        self.alert(2)
        self.engine.tick(once=True)
        self.assertEqual(self.engine.count, 1)
        self.assertTrue(self.engine.failed)

    def test_pause_and_observe_do_not_press(self):
        _, press = self.alert(1)
        self.engine.paused = True
        self.engine.tick()
        self.engine.paused = False
        self.engine.observe = True
        self.engine.tick()
        self.advance(5)
        self.engine.tick()
        press.assert_not_called()

    def test_burst_reserves_inflight_actions(self):
        self.engine.burst_limit = 1
        self.alert(1)
        self.alert(2)
        _, third = self.alert(3)
        self.engine.tick(once=True)
        self.assertEqual(self.engine.count, 2)
        self.advance(59)
        self.engine.tick()
        third.assert_not_called()
        self.advance(2)
        self.engine.tick()
        third.assert_called_once()

    def test_once_respects_owner_and_preserves_pid(self):
        with watcher.take_lock(), patch.object(sys, "argv", ["watcher", "--once"]):
            self.assertNotEqual(watcher.main(), 0)
            self.assertEqual(watcher.LOCK_PATH.read_text(), str(os.getpid()))

    def test_failed_scan_exits_nonzero(self):
        with patch.object(sys, "argv", ["watcher", "--once", "--observe"]):
            self.scan.side_effect = TimeoutError()
            self.assertNotEqual(watcher.main(), 0)


if __name__ == "__main__":
    unittest.main()
