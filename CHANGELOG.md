# Changelog

All notable changes to this project are documented here. Versions follow [Semantic Versioning](https://semver.org/).

## [0.3.1] - 2026-12-30
- Fix: `wait` could keep an old view of the Lavish state when the file was written twice within the same clock tick (seen on Windows).

## [0.3.0] - 2026-12-30
- Fix: a page ended with "Send & End" while nobody was listening kept its last notes in the queue forever, because the SessionStart hook skipped ended pages. It now lists them until the notes are collected.
- New `check` hook (Stop and UserPromptSubmit): when a page of the session has queued notes and no live poll, the agent is told to collect them.
- New `wait --session <id>` command: when the poll stopped but the page is still open (for example after `browser_disconnected`), the Stop hook asks the agent to run it in the background. It opens no window and exits when a note is queued, which wakes the agent. Asked at most once every 30 minutes, and never in `claude -p`.
- `list` shows how many notes are queued per page.

## [0.2.0] - 2026-12-06
- Shorter skill, same behaviour: SKILL.md went from 3,172 to about 2,200 characters. Prerequisites, Troubleshooting and Examples are merged into the steps or gone. No code change.

## [0.1.1] - 2026-11-29
- Fix: a page is now recorded only when `lavish-axi` is in command position (after env assignments and launchers such as `npx -y`, `pnpm dlx`, `timeout 30`). `gh pr view -R owner/lavish-axi ...` no longer records a page. Shell redirects (`2>&1`, `>`, `&>`) and heredoc bodies are skipped, and newlines separate commands.

## [0.1.0] - 2026-11-28
- First release: a PostToolUse hook remembers the Lavish pages each session opens or polls, a SessionEnd hook stops the polls left behind, and a SessionStart hook asks the agent to restart them (with `--takeover` and an `--owner` label), mentioning notes already queued. Works in the terminal and the desktop app.
