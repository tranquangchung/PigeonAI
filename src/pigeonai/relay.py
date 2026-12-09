"""Slack-channel mailbox for servers that cannot see the shared directory.

The bot posts `<team>: <message>` to a private channel. A watcher on the team's
server reads the channel, types each message into the team's tmux pane, then
deletes the post (like removing a delivered inbox file).
"""

import html
import re
import subprocess
import time

from .tmux import send_to_pane

POST = re.compile(r"^([\w-]+): (.*)$", re.S)


def post(client, channel: str, team: str, text: str) -> None:
    client.chat_postMessage(channel=channel, text=f"{team}: {text}")


def watch(client, channel: str, panes: dict, interval: float = 3.0) -> None:
    bot_user = client.auth_test()["user_id"]  # only trust posts made by the bot itself
    print(f"Watching Slack channel {channel} -> {panes}", flush=True)
    while True:
        try:
            deliver(client, channel, panes, bot_user)
        except Exception as error:  # network or Slack hiccup: keep the watcher alive
            print(f"Relay error: {error}", flush=True)
        time.sleep(interval)


def deliver(client, channel: str, panes: dict, bot_user: str) -> None:
    messages = client.conversations_history(channel=channel, limit=100)["messages"]
    for message in reversed(messages):  # oldest first
        match = POST.match(message.get("text", ""))
        if message.get("user") != bot_user or not match or match[1] not in panes:
            continue
        text = html.unescape(match[2])  # Slack escapes &, <, >
        try:
            send_to_pane(panes[match[1]], text)
        except subprocess.CalledProcessError:
            print(f"tmux send-keys to {panes[match[1]]} failed (see error above); will retry", flush=True)
            continue
        client.chat_delete(channel=channel, ts=message["ts"])
        print(f"Sent to {panes[match[1]]}: {text[:80]}", flush=True)
