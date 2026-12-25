# Changelog

## Unreleased

- `[users]`: let more Slack users command chosen teams; ignored user IDs are logged.
- `[channels]`: send a team's results to a channel, falling back to DM if Slack refuses. The notify outbox remembers each message's channel and still reads the old format.

## 1.0.5

- PyPI page links to the GitHub repo, issues and changelog; README links to PyPI.

## 1.0.4

- README: logo uses an absolute PNG URL so it shows on PyPI; the diagram keeps "You on Slack" first on GitHub.

## 1.0.3

- **Fix:** `pigeonai notify` (Stop hook) no longer loses messages or prints tracebacks when the network/proxy drops: each send is retried 3 times (2s, 5s backoff; Slack API errors are not retried), unsent messages are queued in `<home>/notify_outbox.jsonl` and delivered in order on the next run, failures print one line to stderr and the hook exits 0. Slack client timeout is now 10s.

## 1.0.2

- **Fix:** the 1.0.1 package on PyPI was built without the `tmux send-keys` fix; messages starting with `-` are now delivered correctly.
- Clearer log message when `tmux send-keys` fails.

## 1.0.1

- **Relay mode:** teams on servers without the shared directory receive messages through a private Slack channel (`[relay]` in `pigeonai.toml`).
- **Simpler config:** a single `[teams]` table replaces `local_teams` / `remote_teams`. The bot always queues messages; `pigeonai watch <team>` delivers them on each server.
- **Fix:** messages starting with `-` no longer break `tmux send-keys` and block the queue.
- **Fewer Slack scopes:** `notify` posts straight to `ALLOWED_USER`, so `im:write` is no longer needed.

## 0.1.0

- First release: `init`, `check`, `bot`, `watch`, `notify`, `hook`.
