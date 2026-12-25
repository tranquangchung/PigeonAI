"""Slack bot: queue `<team>: <message>` from an allowed user for that team's watcher."""

import html
import re
from pathlib import Path

from . import inbox, relay
from .config import Config, load_config, load_env, require

# Optional leading @mention, then "team: message".
COMMAND = re.compile(r"^\s*(?:<@\w+>\s*)?([\w-]+)\s*:\s*(.+)$", re.S)


def dispatch(home: Path, config: Config, text: str, client=None, allowed=None) -> str:
    """Queue a command for its team and return the reply for Slack.

    allowed: teams this user may command (None = all teams).
    """
    teams = set(config.teams) if allowed is None else set(allowed)
    match = COMMAND.match(text or "")
    team = match[1].lower() if match else None
    if team not in config.teams:
        return f"Usage: `<team>: <message>`. Teams: {', '.join(sorted(teams))}"
    if team not in teams:
        return f"⛔ You can't command *{team}*. Your teams: {', '.join(sorted(teams))}"
    body = html.unescape(match[2].strip())  # Slack escapes &, <, >
    if team in config.relay_teams:
        relay.post(client, config.relay_channel, team, body)
    else:
        inbox.post(home, team, body)
    return f"📨 Sent to *{team}*"


def handle(home: Path, config: Config, owner: str, event: dict, say, client=None) -> None:
    """Answer one Slack message. `owner` (ALLOWED_USER) may command every team."""
    if event.get("subtype") or event.get("bot_id"):
        return
    user = event.get("user")
    allowed = None if user == owner else config.users.get(user)
    if user != owner and not allowed:
        print(f"Ignored message from unknown user {user}", flush=True)
        return
    say(dispatch(home, config, event.get("text", ""), client, allowed))


def run(home: Path) -> None:
    from slack_bolt import App
    from slack_bolt.adapter.socket_mode import SocketModeHandler

    load_env(home)
    config = load_config(home)
    owner = require("ALLOWED_USER")
    app = App(token=require("SLACK_BOT_TOKEN"))

    def on_message(event, say):
        handle(home, config, owner, event, say, app.client)

    app.event("message")(on_message)
    app.event("app_mention")(on_message)
    print(f"Teams: {', '.join(sorted(config.teams))}", flush=True)
    SocketModeHandler(app, require("SLACK_APP_TOKEN")).start()
