"""Claude Code Stop hook: send the team-lead's last answer to Slack.

It goes to the team's channel from [channels], else to the allowed user's DM.
If Slack refuses the channel, it goes to the DM instead.

Network hiccups (e.g. a flaky proxy) must not lose messages or spam the
session with tracebacks: each send is retried, and a message that still
cannot be sent is queued in <home>/notify_outbox.jsonl and delivered on the
next successful run.
"""

import json
import sys
import time
from pathlib import Path

from .config import load_channels, load_env, require

MAX_CHARS = 39000  # Slack truncates messages at 40k characters
RETRY_DELAYS = (2, 5)  # seconds to wait before the 2nd and 3rd attempt
# Slack API errors that are temporary, so not a refusal of the channel.
TEMPORARY_ERRORS = {"ratelimited", "rate_limited", "internal_error", "fatal_error",
                    "service_unavailable", "request_timeout"}
OUTBOX = "notify_outbox.jsonl"


def team_name(payload: dict) -> str:
    """The name shown after ✅, and the key looked up in [channels]."""
    return Path(payload.get("cwd") or ".").name


def format_message(payload: dict):
    text = (payload.get("last_assistant_message") or "").strip()
    if not text:
        return None
    return f"✅ *{team_name(payload)}*\n{text[:MAX_CHARS]}"


def _is_network_error(exc: Exception) -> bool:
    from slack_sdk.errors import SlackApiError

    # A Slack API error (bad token, unknown channel...) will not fix itself.
    return not isinstance(exc, SlackApiError)


def _send(post, text: str, channel) -> None:
    for delay in (*RETRY_DELAYS, None):
        try:
            post(text, channel)
            return
        except Exception as exc:
            if delay is None or not _is_network_error(exc):
                raise
            time.sleep(delay)


def _send_or_dm(post, text: str, channel) -> None:
    """Send to `channel` (None = DM); fall back to the DM if Slack refuses the channel."""
    from slack_sdk.errors import SlackApiError

    try:
        _send(post, text, channel)
    except SlackApiError as exc:
        error = exc.response.get("error")
        if channel is None or error in TEMPORARY_ERRORS:
            raise
        print(f"pigeonai notify: Slack từ chối channel {channel} ({error}); chuyển về DM", file=sys.stderr)
        _send(post, text, None)


def _read_outbox(path: Path) -> list:
    """Queued (text, channel) pairs. Old lines have no channel: they go to the DM."""
    if not path.exists():
        return []
    items = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            item = json.loads(line)
            items.append((item["text"], item.get("channel")))
        except (ValueError, KeyError, TypeError):
            continue
    return items


def _write_outbox(path: Path, items: list) -> None:
    if items:
        path.write_text("".join(json.dumps({"text": t, "channel": c}, ensure_ascii=False) + "\n"
                                for t, c in items), encoding="utf-8")
    elif path.exists():
        path.unlink()


def deliver(post, message, outbox: Path, channel=None) -> list:
    """Send queued messages then `message`; return the unsent (text, channel) pairs."""
    pending = _read_outbox(outbox) + ([(message, channel)] if message else [])
    for i, (text, target) in enumerate(pending):
        try:
            _send_or_dm(post, text, target)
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

    payload = json.load(sys.stdin)
    message = format_message(payload)
    outbox = Path(home) / OUTBOX
    if not message and not outbox.exists():
        return
    load_env(home)
    client = WebClient(token=require("SLACK_BOT_TOKEN"), timeout=10)
    owner = require("ALLOWED_USER")
    channel = load_channels(Path(home)).get(team_name(payload))
    # A user ID as channel posts to the app's DM with that user (needs only chat:write).
    deliver(lambda text, target: client.chat_postMessage(channel=target or owner, text=text),
            message, outbox, channel)
