"""While the screen is locked the engine presses nothing and says so once."""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import watcher_mac as watcher


class LockedScreenTests(unittest.TestCase):
    def setUp(self):
        self.locked, self.waiting = True, 1
        for name, fake in (("_screen_locked", lambda: self.locked),
                           ("_consent_windows", lambda pids: self.waiting)):
            patcher = patch.object(watcher, name, side_effect=fake)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.engine = watcher.Engine()
        self.engine.log = Mock()
        self.engine.chrome_pids = Mock(return_value=[])
        self.engine.find_dialog_hosts = Mock(return_value=[])

    def errors(self):
        return [c.args[0] for c in self.engine.log.call_args_list if c.args[1:] == ("ERROR",)]

    def test_locked_sweeps_look_for_nothing_and_log_once(self):
        self.engine.chrome_pids.return_value = [101]
        for _ in range(5):
            self.engine.sweep()
        self.engine.find_dialog_hosts.assert_not_called()
        self.assertEqual(len(self.errors()), 1)
        self.assertIn("(1 on screen)", self.errors()[0])

    def test_another_waiting_prompt_is_logged(self):
        self.engine.sweep()
        self.waiting = 2
        self.engine.sweep()
        self.engine.sweep()
        self.assertEqual(len(self.errors()), 2)
        self.assertIn("(2 on screen)", self.errors()[1])

    def test_unlock_resumes_scanning_and_a_second_lock_is_reported(self):
        self.engine.chrome_pids.return_value = [101]
        self.engine.sweep()
        self.locked = False
        self.engine.sweep()
        self.engine.sweep()
        self.assertEqual(self.engine.find_dialog_hosts.call_count, 2)
        resumed = [c for c in self.engine.log.call_args_list if "screen unlocked" in c.args[0]]
        self.assertEqual(len(resumed), 1)
        self.locked = True
        self.engine.sweep()
        self.assertEqual(len(self.errors()), 2)


if __name__ == "__main__":
    unittest.main()
