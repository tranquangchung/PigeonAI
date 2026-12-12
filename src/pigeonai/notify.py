"""Claude Code Stop hook: DM the team-lead's last answer to the allowed user.

Network hiccups (e.g. a flaky proxy) must not lose messages or spam the
session with tracebacks: each send is retried, and a message that still
cannot be sent is queued in <home>/notify_outbox.jsonl and delivered on the
next successful run.
"""

import json
import sys
import time
from pathlib import Path

from .config import load_env, require

MAX_CHARS = 39000  # Slack truncates messages at 40k characters
RETRY_DELAYS = (2, 5)  # seconds to wait before the 2nd and 3rd attempt
OUTBOX = "notify_outbox.jsonl"


def format_message(payload: dict):
    text = (payload.get("last_assistant_message") or "").strip()
    if not text:
        return None
    team = Path(payload.get("cwd") or ".").name
    return f"✅ *{team}*\n{text[:MAX_CHARS]}"


def _is_network_error(exc: Exception) -> bool:
    from slack_sdk.errors import SlackApiError

    # A Slack API error (bad token, unknown channel...) will not fix itself.
    return not isinstance(exc, SlackApiError)


def _send(post, text: str) -> None:
    for delay in (*RETRY_DELAYS, None):
        try:
            post(text)
            return
        except Exception as exc:
            if delay is None or not _is_network_error(exc):
                raise
            time.sleep(delay)


def _read_outbox(path: Path) -> list:
    if not path.exists():
        return []
    items = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            items.append(json.loads(line)["text"])
        except (ValueError, KeyError):
            continue
    return items


def _write_outbox(path: Path, texts: list) -> None:
    if texts:
        path.write_text("".join(json.dumps({"text": t}, ensure_ascii=False) + "\n" for t in texts),
                        encoding="utf-8")
    elif path.exists():
        path.unlink()


def deliver(post, message, outbox: Path) -> list:
    """Send queued messages then `message`; return what is still unsent."""
    pending = _read_outbox(outbox) + ([message] if message else [])
    for i, text in enumerate(pending):
        try:
            _send(post, text)
        except Exception as exc:
            left = pending[i:]
            _write_outbox(outbox, left)
            print(f"pigeonai notify: chưa gửi được Slack ({type(exc).__name__}: {exc}); "
                  f"{len(left)} tin đang chờ gửi lại lần sau", file=sys.stderr)
            return left
    _write_outbox(outbox, [])
    return []


def run(home: Path) -> None:
    from slack_sdk import WebClient

    message = format_message(json.load(sys.stdin))
    outbox = Path(home) / OUTBOX
    if not message and not outbox.exists():
        return
    load_env(home)
    client = WebClient(token=require("SLACK_BOT_TOKEN"), timeout=10)
    channel = require("ALLOWED_USER")
    # A user ID as channel posts to the app's DM with that user (needs only chat:write).
    deliver(lambda text: client.chat_postMessage(channel=channel, text=text), message, outbox)
