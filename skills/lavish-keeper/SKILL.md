---
name: lavish-keeper
description: Keeps the Lavish review listener (lavish-axi poll) alive across Claude Code sessions. Use when a SessionStart message from lavish-keeper asks to restart a poll, when the user says the Lavish listener dropped ("caiu a escuta", "the poll died", "notes are not arriving"), or to inspect which pages a session was watching.
version: "0.3.0"
metadata:
  author: Lucas Saldanha Werneck <lucas@2olhares.com>
  tags: [lavish, lavish-axi, poll, hooks, sessions]
---

# lavish-keeper

A Lavish page is reviewed through `lavish-axi poll`, a command of the Claude session: when the session closes, nobody reads the notes. lavish-keeper remembers which pages each session opened, stops leftover polls when the session closes, and when it opens again asks the agent to restart them.

## Steps

1. A SessionStart message from lavish-keeper lists `npx -y lavish-axi poll <file> --owner <label> --takeover`: run each as its own tracked background Bash command (`run_in_background: true`), before anything else in the turn, then carry on with the user's request.
2. Queued notes come back at once: read the whole output, save the notes to a file, say how many you read, and only then change anything.
3. Do not tell the user a page is being watched until its background poll is running.
4. A page the user ended is listed only while it has queued notes: the poll collects them once. Never reopen it without being asked.
5. When lavish-keeper says nobody is listening, run its `wait --session <id>` command as a tracked background command. It wakes you when a note is queued; then run the poll it prints.
6. `python3 "${CLAUDE_PLUGIN_ROOT}/bin/lavish-keeper" list` shows what is remembered (empty for a session = no `lavish-axi` command went through Bash in it, or the page was ended); `forget <session-id>` or `forget --all` drops pages. A poll answering `LISTENER_ACTIVE` means another poll holds the page: re-run with `--takeover` (the hook's command already has it).

## Limits

- A hook cannot wake an idle session: only a background command of the agent (the poll or `wait`) can. A closed session is not woken by a note; notes wait in Lavish.
- Pages are matched to a session by the `lavish-axi` commands it ran through Bash; a page opened outside a session is not tracked. After `/clear` the pages pass to the new session if it starts in the same folder within 15 minutes.
