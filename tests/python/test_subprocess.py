import sys
import time
import unittest
from audio_engine import dsp

class ProcessTests(unittest.TestCase):
    def test_worker_subprocess_has_no_interactive_input(self):
        out, _ = dsp.run([sys.executable, '-c', 'import sys; print(repr(sys.stdin.read()))'], timeout=2)
        self.assertEqual(out.strip(), b"''")

    def test_stalled_process_is_killed_with_a_bounded_error(self):
        started = time.monotonic()
        with self.assertRaisesRegex(RuntimeError, 'operation limit'):
            dsp.run([sys.executable, '-c', 'import time; time.sleep(30)'], timeout=.1)
        self.assertLess(time.monotonic() - started, 2)
