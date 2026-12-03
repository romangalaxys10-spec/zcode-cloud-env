# Changelog

## 0.1.0 - 2026-12-03

- Initial release: per-repo detached tmux sessions named `agenv-<sha8>`, created with `start --repo PATH [--host USER@BOX] [--cmd ...]`.
- `exec`, `status`, `logs`, `ports`, and `stop` subcommands; `stop --all` refuses without `--yes`.
- SSH server mode: with `--host`, all tmux calls wrap as `ssh host tmux ...` so the environment lives on the server.
- Registry at `~/.zcode/cloud-env/registry.json`; missing tmux fails fast with a clear message, no fallback multiplexer.
