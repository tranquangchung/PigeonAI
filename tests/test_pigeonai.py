import json

from pigeonai import bot, inbox, notify, setup
TEAMS = {"backend": "s:0.0", "research": "r:0.0"}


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
