# Cloud Env

Per-repo tmux environments that outlive ZCode. One detached session per repo, close the laptop, the task continues.

> **Attribution**: feature idea from OpenAI Codex cloud (environment outlives the session),
> plus AntiGem server mode (env lives on the box, reached over SSH,
> [SantoshKurmi/antigem](https://github.com/SantoshKurmi/antigem), GPLv3).
> Independent implementation. Not affiliated with OpenAI.

## Why

Agents start long builds and dev servers, then the ZCode session ends and everything dies with it. The user closes the laptop and the "background" work is not background at all. Cloud env puts each repo in a detached tmux session so the work survives the session, the laptop lid, and the reboot. Point it at an SSH host and the environment lives on the server instead of the laptop.

## How it works

| Piece | What it does |
|-------|--------------|
| Session | `agenv-<sha8-of-repo-path>`, detached tmux, one per repo |
| CLI | stdlib `scripts/cloud.py`: `start`, `exec`, `status`, `stop`, `logs`, `ports` |
| Registry | `~/.zcode/cloud-env/registry.json` maps session name to repo and host |
| Server mode | `--host USER@BOX` wraps everything as `ssh host tmux ...`, env lives on the server |
| Skill | Start an env before a long build; check status; never kill a session the user did not name; `stop --all` requires `--yes` |

## Install

Option A, self-installable marketplace:

1. This folder is already under `~/.zcode/workspace/default/plugins/cloud-env`.
2. Plugin Marketplace, Add, Add Plugin Marketplace, paste that folder path, Install.

Option B, manual: copy the folder into your ZCode `plugins/` directory.

## Try it

```bash
/cloud-env start ~/projects/app "npm run build:watch"
/cloud-env status
/cloud-env exec ~/projects/app "npm test"
```

Expected: a JSON line with the session name `agenv-…`, then the session list, then the captured pane after the command.

## Requirements

- `tmux` on PATH (locally, or on the SSH host when using `--host`)
- `ssh` configured for the host when using server mode
- `lsof` (or `ss`) for the `ports` subcommand
- Python 3 (stdlib only)

## Limits

- `exec` waits 1.5 s before capturing the pane; slow commands show partial output, use `logs` later.
- No container isolation, quota, or billing. This is tmux, not a cloud VM.
- If tmux is missing, the script says so and stops. No fallback multiplexer.

---

<p align="center">
  <a href="https://z.ai/subscribe?ic=R0K78RJKNW"><img alt="z.ai coding plans - 10% OFF coupon" src="https://img.shields.io/badge/z.ai%20coding%20plans-10%25%20OFF%20coupon-blueviolet" /></a>
  <a href="https://zcode.z.ai/invite/ALWM9JUA"><img alt="Try ZCode free" src="https://img.shields.io/badge/Try%20ZCode-free%20invite-0969da" /></a>
</p>

## License

MIT. See LICENSE.
