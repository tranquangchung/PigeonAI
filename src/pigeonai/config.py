"""Settings live in a PigeonAI home directory: `.env` (secrets) + `pigeonai.toml` (teams)."""

import os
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


def load_teams(home: Path) -> dict:
    """Return {team: tmux pane} from the [teams] table."""
    path = home / CONFIG_FILE
    if not path.exists():
        raise SystemExit(f"{path} not found. Run `pigeonai init` first.")
    teams = tomllib.loads(path.read_text(encoding="utf-8")).get("teams", {})
    if not teams:
        raise SystemExit(f"No teams in {path}. Add them under [teams].")
    return {name.lower(): pane for name, pane in teams.items()}
