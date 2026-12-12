import json

from pigeonai.config import Config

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

    def down(text):
        calls.append(text)
        raise URLError("proxy down")

    # Proxy down: 3 attempts, nothing raised, message kept in the outbox.
    assert notify.deliver(down, "a", outbox) == ["a"]
    assert len(calls) == 3 and outbox.exists()

    # Flaky: fails once then works -> queued "a" and new "b" both sent, outbox cleared.
    state = {"n": 0}

    def flaky(text):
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

    def bad_token(text):
        calls.append(text)
        raise SlackApiError("invalid_auth", {"ok": False})

    assert notify.deliver(bad_token, "x", tmp_path / notify.OUTBOX) == ["x"]
    assert len(calls) == 1
