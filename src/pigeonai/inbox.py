"""File-based mailbox: the bot writes to inbox/<team>/, a watcher on the team's server delivers."""

import subprocess
import time
from pathlib import Path

from .tmux import send_to_pane


def inbox_dir(home: Path, team: str) -> Path:
    path = home / "inbox" / team
    path.mkdir(parents=True, exist_ok=True)
    return path


def post(home: Path, team: str, text: str) -> Path:
    """Write atomically: a watcher never sees a half-written .txt file."""
    folder = inbox_dir(home, team)
    name = str(time.time_ns())
    tmp = folder / f"{name}.tmp"
    tmp.write_text(text, encoding="utf-8")
    return tmp.rename(folder / f"{name}.txt")


def watch(home: Path, panes: dict, interval: float = 2.0) -> None:
    """Deliver each team's inbox to its tmux pane. panes: team -> pane."""
    folders = {team: inbox_dir(home, team) for team in panes}
    for team, folder in folders.items():
        print(f"Watching {folder} -> {panes[team]}", flush=True)
    while True:
        for team, folder in folders.items():
            deliver(folder, panes[team])
        time.sleep(interval)


def deliver(folder: Path, pane: str) -> None:
    for file in sorted(folder.glob("*.txt")):
        text = file.read_text(encoding="utf-8").strip()
        try:
            if text:
                send_to_pane(pane, text)
        except subprocess.CalledProcessError:
            print(f"tmux send-keys to {pane} failed (see error above); will retry", flush=True)
            return
        file.unlink()
        print(f"Sent to {pane}: {text[:80]}", flush=True)
