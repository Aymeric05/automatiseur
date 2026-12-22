import unittest
from unittest.mock import patch

from twitch_auto_clipper import __main__ as entry


class CrashExitCodeTests(unittest.TestCase):
    def test_a_crash_exits_with_a_code_that_restarts_the_app(self):
        with patch.object(entry, "main", side_effect=MemoryError), patch("traceback.print_exc"):
            self.assertNotIn(entry.run(), (0, 1))

    def test_a_normal_exit_code_is_kept(self):
        with patch.object(entry, "main", return_value=1):
            self.assertEqual(entry.run(), 1)


if __name__ == "__main__":
    unittest.main()
