# Changelog

All notable changes to this project are documented here. Versions follow [Semantic Versioning](https://semver.org/).

## [0.2.0] - 2026-12-06
- Shorter skill, same behaviour: SKILL.md went from 3,172 to about 2,200 characters. Prerequisites, Troubleshooting and Examples are merged into the steps or gone. No code change.

## [0.1.1] - 2026-11-29
- Fix: a page is now recorded only when `lavish-axi` is in command position (after env assignments and launchers such as `npx -y`, `pnpm dlx`, `timeout 30`). `gh pr view -R owner/lavish-axi ...` no longer records a page. Shell redirects (`2>&1`, `>`, `&>`) and heredoc bodies are skipped, and newlines separate commands.

## [0.1.0] - 2026-11-28
- First release: a PostToolUse hook remembers the Lavish pages each session opens or polls, a SessionEnd hook stops the polls left behind, and a SessionStart hook asks the agent to restart them (with `--takeover` and an `--owner` label), mentioning notes already queued. Works in the terminal and the desktop app.
