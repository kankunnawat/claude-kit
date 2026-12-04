"""Offline checks for tg_send.py: the refusals and the dry run never reach the network."""
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tg_send.py')


def run(text, *extra):
    with tempfile.NamedTemporaryFile('w', suffix='.md', delete=False) as f:
        f.write(text)
    try:
        env = {'PATH': os.environ['PATH'], 'TG_ENV': '/nonexistent'}
        return subprocess.run(
            [sys.executable, '-I', SCRIPT, '--chat', '-100123', '--topic', '45', '--file', f.name, *extra],
            check=False, capture_output=True, text=True, env=env)
    finally:
        os.unlink(f.name)


class TgSendTest(unittest.TestCase):
    def test_empty_file_is_refused(self):
        r = run('  \n\n')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('empty', r.stderr)

    def test_over_limit_is_refused(self):
        r = run('x' * 4097)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('4097 characters', r.stderr)

    def test_at_limit_passes_dry(self):
        r = run('x' * 4096, '--dry')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('4096 characters', r.stdout)

    def test_dry_sends_nothing_and_needs_no_token(self):
        r = run('Loong, hello.\n\nSecond line.\n', '--dry')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('chat -100123 topic 45', r.stdout)
        self.assertIn('first line: Loong, hello.', r.stdout)


if __name__ == '__main__':
    unittest.main()
