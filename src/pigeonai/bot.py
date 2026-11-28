"""Slack bot: put `<team>: <message>` from the allowed user into that team's inbox."""

import html
import re
from pathlib import Path

from .config import load_env, load_teams, require
from .inbox import post

# Optional leading @mention, then "team: message".
COMMAND = re.compile(r"^\s*(?:<@\w+>\s*)?([\w-]+)\s*:\s*(.+)$", re.S)


def dispatch(home: Path, teams: dict, text: str) -> str:
    """Queue a command for its team and return the reply for Slack."""
    match = COMMAND.match(text or "")
    team = match[1].lower() if match else None
    if team not in teams:
        return f"Usage: `<team>: <message>`. Teams: {', '.join(sorted(teams))}"
    post(home, team, html.unescape(match[2].strip()))  # Slack escapes &, <, >
    return f"📨 Sent to *{team}*"


def run(home: Path) -> None:
    from slack_bolt import App
    from slack_bolt.adapter.socket_mode import SocketModeHandler

    load_env(home)
    teams = load_teams(home)
    allowed = require("ALLOWED_USER")
    app = App(token=require("SLACK_BOT_TOKEN"))

    def handle(event, say):
        if event.get("user") != allowed or event.get("subtype") or event.get("bot_id"):
            return
        say(dispatch(home, teams, event.get("text", "")))

    app.event("message")(handle)
    app.event("app_mention")(handle)
    print(f"Teams: {', '.join(sorted(teams))}", flush=True)
    SocketModeHandler(app, require("SLACK_APP_TOKEN")).start()
