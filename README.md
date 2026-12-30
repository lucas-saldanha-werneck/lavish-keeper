# lavish-keeper

[![CI](https://github.com/lucas-saldanha-werneck/lavish-keeper/actions/workflows/test.yml/badge.svg)](https://github.com/lucas-saldanha-werneck/lavish-keeper/actions/workflows/test.yml)
[![License](https://img.shields.io/github/license/lucas-saldanha-werneck/lavish-keeper)](LICENSE)
[![Version](https://img.shields.io/badge/version-0.3.0-blue)](CHANGELOG.md)
[![plugin score](https://img.shields.io/badge/plugin%20score-98.8%20A-brightgreen)](https://github.com/NVIDIA/SkillEvaluator)

Keeps the review listener of [lavish-axi](https://github.com/kunchenguid/lavish-axi) alive while a Claude Code session is open, and brings it back when the session opens again.

Lavish turns an agent's HTML page into something you can annotate; your notes come back to the agent through `lavish-axi poll`. That poll is a command of the Claude session, so when the session closes (window shut, app quit, reboot) the listener is gone and your next note goes nowhere until you ask the agent to listen again. lavish-keeper does that part for you.

## What it does

| Hook | What happens |
|---|---|
| `PostToolUse` (Bash) | When the agent runs `lavish-axi <page>`, `poll`, `reply` or `end`, the page is remembered for that session (`~/.local/state/lavish-keeper/sessions/<session-id>.json`) |
| `SessionEnd` | Stops the `lavish-axi poll` processes left behind for that session's pages, unless another open session also watches the page. Not on `/clear` |
| `SessionStart` | Asks the agent (through `additionalContext`) to start `npx -y lavish-axi poll <page> --owner claude-<id> --takeover` as a background command for each remembered page that is still open or still has queued notes, and says how many notes are waiting |
| `Stop`, `UserPromptSubmit` | If a page of the session has queued notes and no live poll, tells the agent to collect them. On `Stop`, if an open page has no listener at all, asks the agent to run `lavish-keeper wait` in the background (at most once every 30 minutes, never in `claude -p`) |

Your notes are never at risk: Lavish keeps queued notes in its own state (`~/.lavish-axi/state.json`) until a poll delivers them, and a poll that is cut off gives them back. The hook only reads that file.

`lavish-keeper wait` covers what the poll cannot: lavish-axi ends a poll when the review window stays closed (`browser_disconnected`), so a note sent after you reopen the page would find nobody. `wait` opens no window; it reads the Lavish state every 5 seconds and exits when a note is queued, which wakes the agent.

The restart is done by the agent, not by a detached process, on purpose: only a tracked background command of the agent can wake it when a note arrives (lavish-axi's own guidance forbids `nohup`-style pollers for the same reason).

Works wherever Claude Code fires SessionStart, SessionEnd and PostToolUse hooks: the terminal and the desktop app ([hooks reference](https://code.claude.com/docs/en/hooks), read 2026-11-28). After `/clear` the session id changes, so pages pass to the new session when it starts in the same folder within 15 minutes.

## Install

```
/plugin marketplace add lucas-saldanha-werneck/lucas-tools
/plugin install lavish-keeper@lucas-tools
```

Skill only (any agent): `npx skills add lucas-saldanha-werneck/lavish-keeper`

or load it from a clone: `claude --plugin-dir /path/to/lavish-keeper`. Restart the session so the hooks load.

## Commands

```
python3 bin/lavish-keeper list            # sessions and the pages they watch
python3 bin/lavish-keeper wait --session <id>  # silent until a note is queued (the agent runs this)
python3 bin/lavish-keeper forget <id>     # drop one session (or --all)
```

## Limits

- A closed session cannot be woken by a note. The note waits in Lavish and the session gets the restart request when it opens.
- Only pages the session opened through its Bash tool are tracked.
- Stopping leftover polls needs `pgrep` (macOS, Linux). On Windows the restart still works through `--takeover`, but the plugin cannot tell that a listener died, so it only reports queued notes.

## Tests

`bash tests/run.sh` (Python 3.8+; no Lavish server needed).

MIT licensed.
