# Changelog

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
