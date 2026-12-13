"""Offline checks for tg_send.py: nothing here reaches the network."""
import contextlib
import importlib.util
import io
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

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


def load_script():
    spec = importlib.util.spec_from_file_location('tg_send', SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class AfterSendTest(unittest.TestCase):
    """The paths after the text went out, with Telegram replaced by a fake post()."""

    def setUp(self):
        self.mod = load_script()
        self.mod.token = lambda _: '123:fake'
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.text = os.path.join(self.dir.name, 'msg.md')
        with open(self.text, 'w') as f:
            f.write('TLDR')
        self.doc = os.path.join(self.dir.name, 'สรุปแผน.html')
        with open(self.doc, 'wb') as f:
            f.write(b'<p>plan</p>')
        self.calls = []

    def send(self, document_reply, *extra):
        def fake_post(url, body, content_type, timeout):
            method = url.rsplit('/', 1)[1]
            self.calls.append(method)
            if method == 'sendMessage':
                return {'message_id': 7, 'text': 'TLDR'}, None
            if isinstance(document_reply, Exception):
                raise document_reply
            return document_reply
        self.mod.post = fake_post
        argv = ['tg_send.py', '--chat', '-1003843807852', '--file', self.text, '--document', self.doc, *extra]
        out = io.StringIO()
        with mock.patch.object(sys, 'argv', argv), contextlib.redirect_stdout(out):
            try:
                self.mod.main()
                code = 0
            except SystemExit as e:
                code = e.code
        return code, out.getvalue()

    def test_general_gets_a_group_link_and_a_renamed_document_passes(self):
        code, out = self.send(({'message_id': 8, 'document': {'file_name': 'สรปแผน.html', 'file_size': 11}}, None))
        self.assertEqual(code, 0)
        self.assertIn('sent: message 7, text matches the file, https://t.me/c/3843807852/7', out)
        self.assertIn('renamed by Telegram from สรุปแผน.html', out)
        self.assertIn('as message 8, https://t.me/c/3843807852/8', out)

    def test_size_mismatch_fails_after_send(self):
        code, _ = self.send(({'message_id': 8, 'document': {'file_name': 'x.html', 'file_size': 3}}, None))
        self.assertIn('stored 3 bytes; the file is 11 bytes', code)

    def test_document_refusal_warns_never_to_rerun(self):
        code, out = self.send((None, 'Bad Request: file is too big'))
        self.assertIn('sent: message 7', out)
        self.assertIn('document failed: Bad Request: file is too big', code)
        self.assertIn('never run this again', code)
        self.assertEqual(self.calls, ['sendMessage', 'sendDocument'])

    def test_document_timeout_warns_never_to_rerun(self):
        code, _ = self.send(TimeoutError('timed out'))
        self.assertIn('may or may not have gone out', code)
        self.assertIn('never run this again', code)

    def test_text_refusal_sends_no_document(self):
        def fake_post(url, body, content_type, timeout):
            self.calls.append(url.rsplit('/', 1)[1])
            return None, 'Forbidden: bot was kicked'
        self.mod.post = fake_post
        argv = ['tg_send.py', '--chat', '-100123', '--file', self.text, '--document', self.doc]
        with mock.patch.object(sys, 'argv', argv), self.assertRaises(SystemExit) as e:
            self.mod.main()
        self.assertEqual(e.exception.code, 'send failed: Forbidden: bot was kicked')
        self.assertEqual(self.calls, ['sendMessage'])


class TokenTest(unittest.TestCase):
    def test_token_with_a_comment_is_refused_without_printing_it(self):
        with tempfile.NamedTemporaryFile('w', suffix='.env', delete=False) as f:
            f.write('TELEGRAM_BOT_TOKEN=123:secretvalue # atlas\n')
        self.addCleanup(os.unlink, f.name)
        with self.assertRaises(SystemExit) as e:
            load_script().token(f.name)
        self.assertIn('not a bare token', e.exception.code)
        self.assertNotIn('secretvalue', e.exception.code)


if __name__ == '__main__':
    unittest.main()
