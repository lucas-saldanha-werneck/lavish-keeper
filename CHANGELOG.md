# Changelog

All notable changes to this project are documented here. Versions follow [Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-11-28
- First release: a PostToolUse hook remembers the Lavish pages each session opens or polls, a SessionEnd hook stops the polls left behind, and a SessionStart hook asks the agent to restart them (with `--takeover` and an `--owner` label), mentioning notes already queued. Works in the terminal and the desktop app.
