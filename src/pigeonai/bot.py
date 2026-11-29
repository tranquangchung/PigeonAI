"""Slack bot: queue `<team>: <message>` from the allowed user for that team's watcher."""

import html
import re
from pathlib import Path

from . import inbox, relay
from .config import Config, load_config, load_env, require

# Optional leading @mention, then "team: message".
COMMAND = re.compile(r"^\s*(?:<@\w+>\s*)?([\w-]+)\s*:\s*(.+)$", re.S)


def dispatch(home: Path, config: Config, text: str, client=None) -> str:
    """Queue a command for its team and return the reply for Slack."""
    match = COMMAND.match(text or "")
    team = match[1].lower() if match else None
    if team not in config.teams:
        return f"Usage: `<team>: <message>`. Teams: {', '.join(sorted(config.teams))}"
    body = html.unescape(match[2].strip())  # Slack escapes &, <, >
    if team in config.relay_teams:
        relay.post(client, config.relay_channel, team, body)
    else:
        inbox.post(home, team, body)
    return f"📨 Sent to *{team}*"


def run(home: Path) -> None:
    from slack_bolt import App
    from slack_bolt.adapter.socket_mode import SocketModeHandler

    load_env(home)
    config = load_config(home)
    allowed = require("ALLOWED_USER")
    app = App(token=require("SLACK_BOT_TOKEN"))

    def handle(event, say):
        if event.get("user") != allowed or event.get("subtype") or event.get("bot_id"):
            return
        say(dispatch(home, config, event.get("text", ""), app.client))

    app.event("message")(handle)
    app.event("app_mention")(handle)
    print(f"Teams: {', '.join(sorted(config.teams))}", flush=True)
    SocketModeHandler(app, require("SLACK_APP_TOKEN")).start()
