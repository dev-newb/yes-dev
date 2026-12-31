"""Reading the locked screen from the login session's own record."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import Quartz
import relay_mac


class LockedScreenTests(unittest.TestCase):
    def test_only_a_locked_session_blocks_connections(self):
        for session, expected in (({"CGSSessionScreenIsLocked": True}, relay_mac.LOCKED),
                                  ({"CGSSessionScreenIsLocked": False}, None), ({}, None), (None, None)):
            with self.subTest(session), patch.object(Quartz, "CGSessionCopyCurrentDictionary", return_value=session):
                self.assertEqual(relay_mac.locked_reason(), expected)


if __name__ == "__main__":
    unittest.main()
