---
description: Start, talk to, and manage a per-repo tmux environment that outlives ZCode
allowed-tools: Agent, WebSearch, WebFetch, Read, Write, Edit, Bash, Grep, Glob
argument-hint: start <repo> [cmd] | exec <repo> <command> | status | stop <repo>|all | logs <repo> | ports <repo>
---

Invoke the `cloud-env` skill with this input: **$ARGUMENTS**

Empty args: run `status` and show the open `agenv-*` sessions with repo,
pid, and created time.
