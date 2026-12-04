#!/usr/bin/env python3
"""Send one owner-approved message to a Telegram group topic as a bot.

  tg_send.py --chat -100123 [--topic 45] --file msg.md [--dry]

Plain text only, no parse mode, link previews off. Refuses empty text and
text over Telegram's 4096-character cap. The bot token comes from the
TELEGRAM_BOT_TOKEN line of the env file (default ~/.hermes/.env, the
owner's one bot; override with TG_ENV). The token is never printed.
After sending it checks that Telegram stored exactly the text sent.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

LIMIT = 4096


def token(env_path):
    with open(env_path) as f:
        for line in f:
            key, _, value = line.strip().partition('=')
            if key == 'TELEGRAM_BOT_TOKEN':
                return value.strip().strip('"').strip("'")
    sys.exit(f'no TELEGRAM_BOT_TOKEN line in {env_path}')


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--chat', required=True, help='group chat id, e.g. -100123')
    p.add_argument('--topic', type=int, help='forum topic id; leave out for a direct chat')
    p.add_argument('--file', required=True)
    p.add_argument('--dry', action='store_true', help='check only, send nothing')
    a = p.parse_args()

    with open(a.file) as f:
        text = f.read().strip()
    if not text:
        sys.exit('refused: the file is empty')
    if len(text) > LIMIT:
        sys.exit(f'refused: {len(text)} characters, Telegram allows {LIMIT}')
    if a.dry:
        print(f'dry: {len(text)} characters to chat {a.chat} topic {a.topic}; first line: {text.splitlines()[0]}')
        return

    env_path = os.path.expanduser(os.environ.get('TG_ENV', '~/.hermes/.env'))
    url = f'https://api.telegram.org/bot{token(env_path)}/sendMessage'
    fields = {
        'chat_id': a.chat,
        'text': text,
        'link_preview_options': json.dumps({'is_disabled': True}),
    }
    if a.topic is not None:
        fields['message_thread_id'] = a.topic
    body = urllib.parse.urlencode(fields).encode()
    try:
        with urllib.request.urlopen(url, data=body, timeout=20) as r:
            res = json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f'send failed: {json.load(e).get("description")}')
    if not res.get('ok'):
        sys.exit(f'send failed: {res.get("description")}')

    msg = res['result']
    link = f'https://t.me/c/{a.chat.removeprefix("-100")}/{a.topic}/{msg["message_id"]}' if a.topic else 'direct chat'
    if msg.get('text') != text:
        sys.exit(f'sent as message {msg["message_id"]} ({link}) but the stored text differs from the file')
    where = ''
    if a.topic:
        topic = (msg.get('reply_to_message') or {}).get('forum_topic_created', {}).get('name', '?')
        where = f' in topic "{topic}"'
    print(f'sent: message {msg["message_id"]}{where}, text matches the file, {link}')


if __name__ == '__main__':
    main()
