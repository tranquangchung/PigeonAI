"""`pigeonai init` and `pigeonai hook` helpers."""

import json
import shlex
import shutil
import sys
from pathlib import Path

from .config import CONFIG_FILE

ENV_TEMPLATE = """SLACK_BOT_TOKEN=xoxb-...
SLACK_APP_TOKEN=xapp-...
ALLOWED_USER=U0...
"""

CONFIG_TEMPLATE = """# One line per team: name = "tmux session:window.pane"
# Message a team on Slack with `<name>: <message>`.
[teams]
backend = "agents:0.0"
research = "research:0.0"

# Optional: teams on servers that cannot see this directory get messages
# through a private Slack channel instead. Copy .env and this file there.
# [relay]
# channel = "C0123456789"
# teams = ["research"]

# Optional: more Slack users, each limited to some teams (ALLOWED_USER may use all).
# [users]
# "U0123456789" = ["backend"]

# Optional: send a team's results to a channel instead of your DM. The key is
# the name shown after ✅. Invite the app to the channel first.
# [channels]
# backend = "C0123456789"
"""


def init(home: Path) -> None:
    home.mkdir(parents=True, exist_ok=True)
    (home / "inbox").mkdir(exist_ok=True)
    for name, content in ((".env", ENV_TEMPLATE), (CONFIG_FILE, CONFIG_TEMPLATE)):
        path = home / name
        if path.exists():
            print(f"Kept existing {path}")
            continue
        path.write_text(content, encoding="utf-8")
        print(f"Created {path}")
    (home / ".env").chmod(0o600)


def hook_command(home: Path) -> str:
    exe = Path(shutil.which("pigeonai") or sys.argv[0]).absolute()
    return f"{shlex.quote(str(exe))} notify --home {shlex.quote(str(home))}"


def install_hook(team_dir: Path, home: Path) -> Path:
    """Add the Stop hook to <team_dir>/.claude/settings.json, keeping existing settings."""
    path = team_dir / ".claude" / "settings.json"
    settings = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    command = hook_command(home)
    stop = settings.setdefault("hooks", {}).setdefault("Stop", [])
    if not any(h.get("command") == command for group in stop for h in group.get("hooks", [])):
        stop.append({"hooks": [{"type": "command", "command": command}]})
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
    return path
