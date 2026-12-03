---
name: cloud-env
description: Give a repo a detached tmux environment that outlives ZCode, so long builds and servers keep running when the laptop closes or the agent session ends. Use when the user says "keep building while I step away", "run this on the server", "close the laptop and the task continues", or when a build/test cycle is longer than one turn.
---

# Cloud Env

Per-repo tmux session, named `agenv-<sha8-of-path>`, created detached.
Inspired by OpenAI Codex cloud (close the laptop, the task continues) and
AntiGem server mode (env lives on the box, reached over SSH).

## Script

`scripts/cloud.py` (Python 3 stdlib only). Registry: `~/.zcode/cloud-env/registry.json`.
Needs `tmux` on PATH locally, or on the SSH host when `--host` is set.
If tmux is missing, the script says so and stops. No fallback to another multiplexer.

```bash
python3 scripts/cloud.py start --repo ~/projects/app --cmd "npm run build:watch"
python3 scripts/cloud.py exec --repo ~/projects/app -- "npm test"
python3 scripts/cloud.py status
python3 scripts/cloud.py logs --repo ~/projects/app -n 100
python3 scripts/cloud.py ports --repo ~/projects/app
python3 scripts/cloud.py stop --repo ~/projects/app
```

Server mode (env lives on the box, commands wrap as `ssh host tmux ...`):

```bash
python3 scripts/cloud.py start --repo /srv/app --host USER@BOX --cmd "./build.sh"
python3 scripts/cloud.py exec --repo /srv/app -- "make test"
```

## Procedure

1. **START BEFORE THE LONG BUILD.** Detect a job that will outlive the
   session (big build, watch mode, dev server, crawl) and start the env
   first. The build runs in tmux, not in a shell that dies with the turn.
2. **CHECK STATUS** before starting. If `status` already lists a session
   for that repo, do not start a second one. Reuse it.
3. **EXEC IS HOW YOU TALK TO IT.** Send commands with `exec`, read
   results with `logs`. Do not attach the session yourself.
4. **NEVER KILL A SESSION THE USER DID NOT NAME.** `stop --repo PATH`
   only for the exact repo the user asked about. If the user says
   "clean up my environments", list them with `status` first and name
   each one in the reply before stopping.
5. **`stop --all` REQUIRES `--yes`.** Without the flag the script
   refuses. Mirror that in your own judgment: treat `stop --all` as a
   destructive batch action, announce it, and only run it when the user
   explicitly asked for "all".

## Output

The script emits one JSON line per result (`{"ok": true, "session": "agenv-…", …}`).
`status` emits one JSON line per session (repo path, pid, created, host)
plus a closing `{"ok": true, "count": N}`.

## Honest limits

- `exec` waits `--wait` seconds (default 1.5) then captures the visible
  pane. Slow commands show partial output; use `logs` later.
- `ports` needs `lsof` (or `ss`) and only sees local listeners. On
  `--host` setups it tells you to run lsof on the server.
- The registry maps session names to repos. Rename a repo directory and
  the old entry stops matching; the new path gets a new `agenv-` name.
- Not a container runtime. No network isolation, no quota, no billing.
  Codex cloud is the feature idea; this is a tmux environment that
  survives the laptop.
