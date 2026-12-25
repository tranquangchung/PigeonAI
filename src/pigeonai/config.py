"""Settings live in a PigeonAI home directory: `.env` (secrets) + `pigeonai.toml` (teams)."""

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11
    import tomli as tomllib

CONFIG_FILE = "pigeonai.toml"


def home_dir(path=None) -> Path:
    """Resolve the home directory: --home, then $PIGEONAI_HOME, then the current directory."""
    return Path(path or os.environ.get("PIGEONAI_HOME") or ".").expanduser().absolute()


def load_env(home: Path) -> None:
    from dotenv import load_dotenv

    load_dotenv(home / ".env")


def require(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"Missing {name} in .env")
    return value


@dataclass
class Config:
    teams: dict                                   # team -> tmux pane
    relay_channel: str = ""                       # Slack channel for relay teams
    relay_teams: set = field(default_factory=set)  # teams reached via Slack, not inbox/
    users: dict = field(default_factory=dict)     # Slack user ID -> teams they may command


def load_channels(home: Path) -> dict:
    """[channels]: name shown after ✅ -> Slack channel ID that gets its results.

    Never raises: the Stop hook must still DM the result if the file is missing or broken.
    """
    path = home / CONFIG_FILE
    if not path.exists():
        return {}
    try:
        channels = tomllib.loads(path.read_text(encoding="utf-8")).get("channels", {})
        return {name: channel for name, channel in channels.items() if isinstance(channel, str)}
    except (OSError, ValueError, AttributeError) as exc:
        print(f"pigeonai notify: không đọc được [channels] trong {path} ({exc}); gửi vào DM", file=sys.stderr)
        return {}


def load_config(home: Path) -> Config:
    path = home / CONFIG_FILE
    if not path.exists():
        raise SystemExit(f"{path} not found. Run `pigeonai init` first.")
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    teams = {name.lower(): pane for name, pane in data.get("teams", {}).items()}
    if not teams:
        raise SystemExit(f"No teams in {path}. Add them under [teams].")
    relay = data.get("relay", {})
    config = Config(teams, relay.get("channel", ""), {t.lower() for t in relay.get("teams", [])})
    if config.relay_teams - teams.keys():
        raise SystemExit(f"[relay] teams must also be listed under [teams] in {path}.")
    if config.relay_teams and not config.relay_channel:
        raise SystemExit(f"[relay] needs a channel ID in {path}.")
    for user, names in data.get("users", {}).items():
        if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
            raise SystemExit(f'[users] {user} must be a list of team names, e.g. ["backend"], in {path}.')
        config.users[user] = {n.lower() for n in names}
        unknown = config.users[user] - teams.keys()
        if unknown:
            raise SystemExit(f"[users] {user}: unknown team(s) {', '.join(sorted(unknown))} in {path}.")
    return config
