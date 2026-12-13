#!/usr/bin/env python3
"""Send one owner-approved message to a Telegram chat or group topic as a bot.

  tg_send.py --chat -100123 [--topic 45] --file msg.md [--document plan.html] [--dry]

Plain text only, no parse mode, link previews off. Refuses empty text and
text over Telegram's 4096-character cap. With --document, the file goes out
right after the text as a reply to it; it must be non-empty and at most
50 MB, Telegram's upload cap for bots. The bot token comes from the
TELEGRAM_BOT_TOKEN line of the env file (default ~/.hermes/.env, the
owner's one bot; override with TG_ENV). The token is never printed.
After sending it checks that Telegram stored exactly the text sent, and
the document's size. Telegram may rename a document (it drops Thai vowel
and tone marks, for example); the output then names both.
"""
import argparse
import http.client
import json
import mimetypes
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid

LIMIT = 4096
DOC_LIMIT = 50 * 1024 * 1024


def token(env_path):
    with open(env_path) as f:
        for line in f:
            key, _, value = line.strip().partition('=')
            if key == 'TELEGRAM_BOT_TOKEN':
                value = value.strip().strip('"').strip("'")
                if not re.fullmatch(r'\d+:[\w-]+', value):
                    sys.exit(f'the TELEGRAM_BOT_TOKEN line in {env_path} is not a bare token '
                             '(digits, a colon, then letters, digits, _ or -)')
                return value
    sys.exit(f'no TELEGRAM_BOT_TOKEN line in {env_path}')


def post(url, body, content_type, timeout):
    """Return (result, None) on success, (None, Telegram's reason) on a refusal."""
    req = urllib.request.Request(url, data=body, headers={'Content-Type': content_type})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            res = json.load(r)
    except urllib.error.HTTPError as e:
        return None, json.load(e).get('description') or f'HTTP {e.code}'
    if not res.get('ok'):
        return None, res.get('description') or 'Telegram answered ok=false'
    return res['result'], None


def multipart(fields, path):
    boundary = uuid.uuid4().hex
    parts = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        for k, v in fields.items()
    ]
    ctype = mimetypes.guess_type(path)[0] or 'application/octet-stream'
    head = (f'--{boundary}\r\nContent-Disposition: form-data; name="document"; '
            f'filename="{os.path.basename(path)}"\r\nContent-Type: {ctype}\r\n\r\n')
    with open(path, 'rb') as f:
        parts.append(head.encode() + f.read() + b'\r\n')
    parts.append(f'--{boundary}--\r\n'.encode())
    return b''.join(parts), f'multipart/form-data; boundary={boundary}'


def link(chat, topic, message_id):
    if not chat.startswith('-100'):
        return 'direct chat'
    path = f'{topic}/{message_id}' if topic else message_id
    return f'https://t.me/c/{chat.removeprefix("-100")}/{path}'


def check_document(path):
    if not os.path.isfile(path):
        sys.exit(f'refused: no file at {path}')
    name = os.path.basename(path)
    if any(c in name for c in '"\r\n'):
        sys.exit(f'refused: rename the document, its name has a quote or line break: {name!r}')
    size = os.path.getsize(path)
    if size == 0:
        sys.exit(f'refused: the document is empty: {path}')
    if size > DOC_LIMIT:
        sys.exit(f'refused: the document is {size} bytes, Telegram allows {DOC_LIMIT}')
    return name, size


def send_document(base, a, reply_to, doc_name, doc_size):
    """Send the document after the text went out. Return a problem line, or None."""
    rerun = 'never run this again, because it would send the text twice'
    fields = {'chat_id': a.chat, 'reply_parameters': json.dumps({'message_id': reply_to})}
    if a.topic is not None:
        fields['message_thread_id'] = a.topic
    body, ctype = multipart(fields, a.document)
    try:
        doc, err = post(f'{base}/sendDocument', body, ctype, 120)
    except (OSError, ValueError, http.client.HTTPException) as e:
        return (f'text sent as message {reply_to}, but the document may or may not have gone out '
                f'({type(e).__name__}: {e}); check the chat, and {rerun}')
    if doc is None:
        return f'text sent as message {reply_to}, but the document failed: {err}; {rerun}'
    stored = doc.get('document') or {}
    doc_link = link(a.chat, a.topic, doc['message_id'])
    if stored.get('file_size') != doc_size:
        return (f'document sent as message {doc["message_id"]} ({doc_link}) but Telegram stored '
                f'{stored.get("file_size")} bytes; the file is {doc_size} bytes')
    shown = stored.get('file_name') or doc_name
    renamed = f' (renamed by Telegram from {doc_name})' if shown != doc_name else ''
    print(f'sent: document {shown}{renamed}, {doc_size} bytes, as message {doc["message_id"]}, {doc_link}',
          flush=True)
    return None


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--chat', required=True, help='group chat id, e.g. -100123')
    p.add_argument('--topic', type=int, help='forum topic id; leave out for General or a direct chat')
    p.add_argument('--file', required=True)
    p.add_argument('--document', help='file to send as a reply to the text, e.g. plan.html')
    p.add_argument('--dry', action='store_true', help='check only, send nothing')
    a = p.parse_args()

    with open(a.file) as f:
        text = f.read().strip()
    if not text:
        sys.exit('refused: the file is empty')
    if len(text) > LIMIT:
        sys.exit(f'refused: {len(text)} characters, Telegram allows {LIMIT}')
    doc_name, doc_size = check_document(a.document) if a.document else (None, None)
    if a.dry:
        print(f'dry: {len(text)} characters to chat {a.chat} topic {a.topic}; first line: {text.splitlines()[0]}')
        if a.document:
            print(f'dry: document {doc_name}, {doc_size} bytes, as a reply to the text')
        return

    env_path = os.path.expanduser(os.environ.get('TG_ENV', '~/.hermes/.env'))
    base = f'https://api.telegram.org/bot{token(env_path)}'
    fields = {
        'chat_id': a.chat,
        'text': text,
        'link_preview_options': json.dumps({'is_disabled': True}),
    }
    if a.topic is not None:
        fields['message_thread_id'] = a.topic
    msg, err = post(f'{base}/sendMessage', urllib.parse.urlencode(fields).encode(),
                    'application/x-www-form-urlencoded', 20)
    if msg is None:
        sys.exit(f'send failed: {err}')

    msg_link = link(a.chat, a.topic, msg['message_id'])
    problems = []
    if msg.get('text') != text:
        problems.append(f'sent as message {msg["message_id"]} ({msg_link}) but the stored text differs from the file')
    else:
        where = ''
        if a.topic:
            topic = (msg.get('reply_to_message') or {}).get('forum_topic_created', {}).get('name', '?')
            where = f' in topic "{topic}"'
        print(f'sent: message {msg["message_id"]}{where}, text matches the file, {msg_link}', flush=True)

    if a.document:
        problem = send_document(base, a, msg['message_id'], doc_name, doc_size)
        if problem:
            problems.append(problem)

    if problems:
        sys.exit('\n'.join(problems))


if __name__ == '__main__':
    main()
