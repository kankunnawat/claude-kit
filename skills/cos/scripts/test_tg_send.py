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


class DocumentTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def doc(self, name, data=b''):
        path = os.path.join(self.dir.name, name)
        with open(path, 'wb') as f:
            f.write(data)
        return path

    def test_dry_names_the_document_and_needs_no_token(self):
        path = self.doc('plan.html', b'<p>plan</p>')
        r = run('TLDR', '--document', path, '--dry')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('document plan.html, 11 bytes', r.stdout)

    def test_missing_document_is_refused(self):
        r = run('TLDR', '--document', os.path.join(self.dir.name, 'gone.html'), '--dry')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('no file at', r.stderr)

    def test_empty_document_is_refused(self):
        r = run('TLDR', '--document', self.doc('plan.html'), '--dry')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('document is empty', r.stderr)

    def test_document_over_50_mb_is_refused(self):
        path = self.doc('big.bin')
        with open(path, 'r+b') as f:
            f.truncate(50 * 1024 * 1024 + 1)
        r = run('TLDR', '--document', path, '--dry')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('52428801 bytes', r.stderr)

    def test_document_name_with_quote_is_refused(self):
        r = run('TLDR', '--document', self.doc('a"b.html', b'x'), '--dry')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('rename the document', r.stderr)

    def test_bad_document_is_refused_before_any_send(self):
        r = run('TLDR', '--document', self.doc('plan.html'))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('document is empty', r.stderr)
        self.assertNotIn('TELEGRAM_BOT_TOKEN', r.stderr)


if __name__ == '__main__':
    unittest.main()
