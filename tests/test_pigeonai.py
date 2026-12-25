import io
import json
import sys

import pytest
from slack_sdk.errors import SlackApiError

from pigeonai.config import Config, load_channels, load_config

from pigeonai import bot, inbox, notify, relay, setup
TEAMS = Config({"backend": "s:0.0", "research": "r:0.0"})


def test_dispatch_writes_inbox(tmp_path):
    assert bot.dispatch(tmp_path, TEAMS, "<@U1> Research: a &amp; b") == "📨 Sent to *research*"
    [file] = (tmp_path / "inbox" / "research").glob("*.txt")
    assert file.read_text() == "a & b"


def test_dispatch_unknown_team(tmp_path):
    assert bot.dispatch(tmp_path, TEAMS, "other: hi").startswith("Usage")


def test_notify_format():
    msg = notify.format_message({"cwd": "/x/backend", "last_assistant_message": "done"})
    assert msg == "✅ *backend*\ndone"
    assert notify.format_message({"cwd": "/x"}) is None


def test_install_hook_merges_and_is_idempotent(tmp_path):
    settings = tmp_path / ".claude" / "settings.json"
    settings.parent.mkdir()
    settings.write_text(json.dumps({"model": "opus"}))
    setup.install_hook(tmp_path, tmp_path)
    setup.install_hook(tmp_path, tmp_path)
    data = json.loads(settings.read_text())
    assert data["model"] == "opus"
    assert len(data["hooks"]["Stop"]) == 1


def test_post_is_atomic(tmp_path):
    path = inbox.post(tmp_path, "research", "hi")
    assert path.suffix == ".txt" and not list(path.parent.glob("*.tmp"))


def test_deliver_sends_and_removes(tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr(inbox, "send_to_pane", lambda pane, text: sent.append((pane, text)))
    path = inbox.post(tmp_path, "research", "hi")
    inbox.deliver(path.parent, "m:0.0")
    assert sent == [("m:0.0", "hi")] and not path.exists()


class FakeSlack:
    def __init__(self):
        self.posts, self.deleted = [], []

    def chat_postMessage(self, channel, text):
        self.posts.append({"user": "UBOT", "text": text.replace("&", "&amp;"), "ts": str(len(self.posts))})

    def conversations_history(self, channel, limit):
        return {"messages": list(reversed(self.posts))}  # newest first, like Slack

    def chat_delete(self, channel, ts):
        self.deleted.append(ts)


def test_relay_round_trip(tmp_path, monkeypatch):
    slack, sent = FakeSlack(), []
    monkeypatch.setattr(relay, "send_to_pane", lambda pane, text: sent.append((pane, text)))
    config = Config({"research": "r:0.0"}, "C1", {"research"})
    assert bot.dispatch(tmp_path, config, "research: a & b", slack) == "📨 Sent to *research*"
    slack.posts.append({"user": "UHUMAN", "text": "research: rm -rf /", "ts": "9"})
    relay.deliver(slack, "C1", {"research": "r:0.0"}, "UBOT")
    assert sent == [("r:0.0", "a & b")] and slack.deleted == ["0"]


def test_notify_retries_then_queues_and_flushes(tmp_path, monkeypatch):
    from urllib.error import URLError

    monkeypatch.setattr(notify, "RETRY_DELAYS", (0, 0))
    outbox = tmp_path / notify.OUTBOX
    sent, calls = [], []

    def down(text, channel):
        calls.append(text)
        raise URLError("proxy down")

    # Proxy down: 3 attempts, nothing raised, message kept in the outbox.
    assert notify.deliver(down, "a", outbox) == [("a", None)]
    assert len(calls) == 3 and outbox.exists()

    # Flaky: fails once then works -> queued "a" and new "b" both sent, outbox cleared.
    state = {"n": 0}

    def flaky(text, channel):
        state["n"] += 1
        if state["n"] == 1:
            raise URLError("blip")
        sent.append(text)

    assert notify.deliver(flaky, "b", outbox) == []
    assert sent == ["a", "b"] and not outbox.exists()


def test_notify_does_not_retry_slack_api_errors(tmp_path, monkeypatch):
    from slack_sdk.errors import SlackApiError

    monkeypatch.setattr(notify, "RETRY_DELAYS", (0, 0))
    calls = []

    def bad_token(text, channel):
        calls.append(text)
        raise SlackApiError("invalid_auth", {"ok": False})

    assert notify.deliver(bad_token, "x", tmp_path / notify.OUTBOX) == [("x", None)]
    assert len(calls) == 1


def _say_to(tmp_path, config, user, text, **extra):
    replies = []
    bot.handle(tmp_path, config, "UOWNER", {"user": user, "text": text, **extra}, replies.append)
    return replies


def _queued(tmp_path, team):
    return [f.read_text() for f in (tmp_path / "inbox" / team).glob("*.txt")]


def test_users_are_limited_to_their_teams(tmp_path, capsys):
    config = Config({"backend": "s:0.0", "research": "r:0.0"}, users={"UGUEST": {"research"}})
    assert _say_to(tmp_path, config, "UGUEST", "research: hi") == ["📨 Sent to *research*"]
    [refusal] = _say_to(tmp_path, config, "UGUEST", "backend: hi")
    assert refusal.startswith("⛔") and not _queued(tmp_path, "backend")
    assert _say_to(tmp_path, config, "UGUEST", "nope")[0].endswith("Teams: research")
    assert _say_to(tmp_path, config, "UOWNER", "backend: yo") == ["📨 Sent to *backend*"]
    assert _say_to(tmp_path, config, "USTRANGER", "research: rm") == []
    assert "USTRANGER" in capsys.readouterr().out
    assert _say_to(tmp_path, config, "UGUEST", "research: edit", subtype="message_changed") == []
    assert _queued(tmp_path, "research") == ["hi"]


def test_load_users_and_channels(tmp_path):
    toml = tmp_path / "pigeonai.toml"
    toml.write_text('[teams]\nhsk = "a:0.0"\n[users]\nU1 = ["HSK"]\n[channels]\nhsk = "C1"\n')
    assert load_config(tmp_path).users == {"U1": {"hsk"}}
    assert load_channels(tmp_path) == {"hsk": "C1"}
    for bad in ('["typo"]', '"hsk"'):
        toml.write_text(f'[teams]\nhsk = "a:0.0"\n[users]\nU1 = {bad}\n')
        with pytest.raises(SystemExit):
            load_config(tmp_path)


def test_load_channels_never_fails(tmp_path):
    assert load_channels(tmp_path) == {}
    (tmp_path / "pigeonai.toml").write_text("[channels\n")
    assert load_channels(tmp_path) == {}


def _refusing(error, sent):
    def post(text, channel):
        if channel:
            raise SlackApiError(error, {"ok": False, "error": error})
        sent.append((text, channel))

    return post


def test_refused_channel_falls_back_to_dm(tmp_path):
    sent = []
    assert notify.deliver(_refusing("not_in_channel", sent), "a", tmp_path / notify.OUTBOX, "C1") == []
    assert sent == [("a", None)]


def test_rate_limit_keeps_the_channel(tmp_path):
    sent = []
    left = notify.deliver(_refusing("ratelimited", sent), "a", tmp_path / notify.OUTBOX, "C1")
    assert left == [("a", "C1")] and sent == []


def test_outbox_keeps_channels_and_reads_old_format(tmp_path, monkeypatch):
    monkeypatch.setattr(notify, "RETRY_DELAYS", (0, 0))
    outbox = tmp_path / notify.OUTBOX
    outbox.write_text('{"text": "old"}\n')

    def down(text, channel):
        raise OSError("proxy down")

    assert notify.deliver(down, "new", outbox, "C1") == [("old", None), ("new", "C1")]
    sent = []
    assert notify.deliver(lambda t, c: sent.append((t, c)), "dm", outbox) == []
    assert sent == [("old", None), ("new", "C1"), ("dm", None)] and not outbox.exists()


@pytest.mark.parametrize("cwd, expected", [("hsk", "C1"), ("/x/backend", "UOWNER")])
def test_notify_run_picks_the_target(tmp_path, monkeypatch, cwd, expected):
    sent = []

    class Client:
        def __init__(self, **kwargs):
            pass

        def chat_postMessage(self, channel, text):
            sent.append(channel)

    (tmp_path / "pigeonai.toml").write_text('[channels]\nhsk = "C1"\n')
    monkeypatch.setenv("SLACK_BOT_TOKEN", "xoxb-test")
    monkeypatch.setenv("ALLOWED_USER", "UOWNER")
    monkeypatch.setattr("slack_sdk.WebClient", Client)
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"cwd": cwd, "last_assistant_message": "hi"})))
    notify.run(tmp_path)
    assert sent == [expected]
