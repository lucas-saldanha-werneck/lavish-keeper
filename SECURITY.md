# Security Policy

## Reporting a vulnerability

Please report it privately: open the repository's **Security** tab and choose **Report a vulnerability**
(https://github.com/lucas-saldanha-werneck/lavish-keeper/security/advisories/new). Please do not open a public issue for a
security problem.

## Supported versions

Only the latest release is supported.

## What lavish-keeper accesses

- Reads the hook JSON Claude Code sends on stdin (session id, folder, transcript path, the Bash command that ran).
- Reads Lavish's own state file (`~/.lavish-axi/state.json`, or `$LAVISH_AXI_STATE_DIR/state.json`) to see which pages exist, are ended or have queued notes. It never writes there.
- Writes one small JSON file per session (page file paths, timestamps) to `~/.local/state/lavish-keeper` (owner-only), and deletes entries 30 days after their session ended.
- Lists processes with `pgrep -f` and sends SIGTERM to `lavish-axi ... poll <page>` processes when a session closes. It matches the page path, so it does not touch other processes.
- No network access.
