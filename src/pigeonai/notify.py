"""Claude Code Stop hook: DM the team-lead's last answer to the allowed user."""

import json
import sys
from pathlib import Path

from .config import load_env, require

MAX_CHARS = 39000  # Slack truncates messages at 40k characters


def format_message(payload: dict):
    text = (payload.get("last_assistant_message") or "").strip()
    if not text:
        return None
    team = Path(payload.get("cwd") or ".").name
    return f"✅ *{team}*\n{text[:MAX_CHARS]}"


def run(home: Path) -> None:
    from slack_sdk import WebClient

    message = format_message(json.load(sys.stdin))
    if not message:
        return
    load_env(home)
    client = WebClient(token=require("SLACK_BOT_TOKEN"))
    # A user ID as channel posts to the app's DM with that user (needs only chat:write).
    client.chat_postMessage(channel=require("ALLOWED_USER"), text=message)
