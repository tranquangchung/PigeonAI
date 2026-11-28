"""PigeonAI: route Slack messages to Claude Code agent teams."""

import argparse
from pathlib import Path

from . import __version__
from .config import home_dir, load_env, require


def check(home: Path) -> None:
    from slack_sdk import WebClient

    load_env(home)
    result = WebClient(token=require("SLACK_BOT_TOKEN"), timeout=15).auth_test()
    print(f"ok: connected as {result['user']} in {result['team']}")


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(prog="pigeonai", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--home", help="directory with .env and pigeonai.toml "
                        "(default: $PIGEONAI_HOME or current directory)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init", help="create .env, pigeonai.toml and inbox/")
    sub.add_parser("check", help="test the Slack bot token")
    sub.add_parser("bot", help="run the Slack bot (one instance only)")
    watch = sub.add_parser("watch", help="deliver messages to the teams running on this server")
    watch.add_argument("teams", nargs="+", metavar="TEAM", help="teams whose tmux pane is on this server")
    watch.add_argument("--interval", type=float, default=2.0)
    sub.add_parser("notify", help="Stop hook entry point (reads hook JSON on stdin)")
    hook = sub.add_parser("hook", help="install the Stop hook in a team directory")
    hook.add_argument("team_dir", type=Path)

    # Accept --home after the subcommand too.
    for p in sub.choices.values():
        p.add_argument("--home", default=argparse.SUPPRESS, help=argparse.SUPPRESS)

    args = parser.parse_args(argv)
    home = home_dir(args.home)

    if args.command == "init":
        from .setup import init
        init(home)
    elif args.command == "check":
        check(home)
    elif args.command == "bot":
        from .bot import run
        run(home)
    elif args.command == "watch":
        from .config import load_teams
        from .inbox import watch
        teams = load_teams(home)
        unknown = [t for t in args.teams if t.lower() not in teams]
        if unknown:
            raise SystemExit(f"Unknown team(s): {', '.join(unknown)}. Known: {', '.join(sorted(teams))}")
        watch(home, {t.lower(): teams[t.lower()] for t in args.teams}, args.interval)
    elif args.command == "notify":
        from .notify import run
        run(home)
    elif args.command == "hook":
        from .setup import install_hook
        path = install_hook(args.team_dir.absolute(), home)
        print(f"Hook installed in {path}. In the team-lead: /exit, then `claude --continue`.")


if __name__ == "__main__":
    main()
