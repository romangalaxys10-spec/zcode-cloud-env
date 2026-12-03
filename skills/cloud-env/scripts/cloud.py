#!/usr/bin/env python3
"""Cloud-style per-repo dev environments on tmux.

One detached tmux session per repo, named `agenv-<sha8-of-path>`, that
outlives ZCode. Close the laptop and the build keeps going. With
`--host USER@BOX` the session is created over SSH so the environment
lives on the server, not the laptop (AntiGem server-mode idea).

Python 3 stdlib only. Needs `tmux` (locally, or on the SSH host).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shlex
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

PREFIX = "agenv-"


def die(msg: str, code: int = 2) -> None:
    print(f"cloud-env: {msg}", file=sys.stderr)
    sys.exit(code)


def emit(obj: dict) -> None:
    print(json.dumps(obj, ensure_ascii=False))


def registry_path() -> Path:
    p = Path.home() / ".zcode" / "cloud-env" / "registry.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def load_registry() -> dict:
    p = registry_path()
    try:
        return json.loads(p.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_registry(reg: dict) -> None:
    registry_path().write_text(json.dumps(reg, indent=2))


def session_name(repo: str) -> str:
    norm = Path(repo).expanduser()
    try:
        norm = norm.resolve()
    except OSError:
        pass
    digest = hashlib.sha256(str(norm).encode()).hexdigest()[:8]
    return f"{PREFIX}{digest}"


def check_tmux_local() -> None:
    if shutil.which("tmux") is None:
        die(
            "tmux not found on PATH. Install tmux (brew install tmux) first. "
            "cloud-env does not fall back to another multiplexer.",
            3,
        )


def run_tmux_remote(host: str, script: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["ssh", host, script],
        capture_output=True,
        text=True,
        timeout=30,
    )


def tmux(host: str | None, *args: str) -> subprocess.CompletedProcess:
    """Run `tmux args...` locally, or over SSH when host is set."""
    if host:
        script = " ".join([
            "tmux",
            *[shlex.quote(a) for a in args],
        ])
        return run_tmux_remote(host, script)
    return subprocess.run(
        ["tmux", *args],
        capture_output=True,
        text=True,
        timeout=30,
    )


def host_has_tmux(host: str) -> None:
    r = run_tmux_remote(host, "command -v tmux >/dev/null 2>&1; echo $?")
    if r.returncode != 0 or "1" in (r.stdout or "").split("\n")[-2:]:
        out = (r.stdout or "").strip()
        if r.returncode != 0:
            die(f"ssh to {host!r} failed: {(r.stderr or '').strip()}", 3)
        if out.endswith("\n1") or out.endswith("1"):
            die(f"tmux not found on {host!r}. Install it there first.", 3)


def find_entry(reg: dict, name: str) -> dict:
    return reg.get(name, {})


def cmd_start(a: argparse.Namespace) -> None:
    reg = load_registry()
    name = session_name(a.repo)
    entry = reg.get(name, {})
    host = a.host or entry.get("host", "")

    if host:
        host_has_tmux(host)
        qname = shlex.quote(name)
        qrepo = shlex.quote(a.repo)
        remote = f"tmux new-session -d -s {qname} && tmux send-keys -t {qname} -l {qrepo} C-m"
        if a.cmd:
            qcmd = shlex.quote(a.cmd)
            remote += f" && tmux send-keys -t {qname} -l {qcmd} C-m"
        r = run_tmux_remote(host, remote)
        if r.returncode != 0:
            die(f"remote tmux start failed on {host!r}: {(r.stderr or r.stdout or '').strip()}", 4)
        emit({"ok": True, "session": name, "repo": a.repo, "host": host, "cmd": a.cmd})
    else:
        check_tmux_local()
        r = tmux(None, "has-session", "-t", name)
        if r.returncode == 0:
            emit({"ok": False, "session": name, "repo": a.repo,
                  "error": f"session {name} already running"})
            sys.exit(1)
        r = tmux(None, "new-session", "-d", "-s", name)
        if r.returncode != 0:
            die(f"tmux new-session failed: {(r.stderr or '').strip()}", 4)
        tmux(None, "send-keys", "-t", name, "-l", a.repo, "C-m")
        time.sleep(0.3)
        if a.cmd:
            tmux(None, "send-keys", "-t", name, "-l", a.cmd, "C-m")
        emit({"ok": True, "session": name, "repo": a.repo, "host": "", "cmd": a.cmd})

    reg[name] = {
        "repo": a.repo,
        "host": host,
        "cmd": a.cmd or "",
        "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    save_registry(reg)


def cmd_exec(a: argparse.Namespace) -> None:
    command = " ".join(a.command)
    reg = load_registry()
    name = session_name(a.repo)
    host = find_entry(reg, name).get("host", "")
    if host:
        qname, qcmd = shlex.quote(name), shlex.quote(command)
        script = f"tmux send-keys -t {qname} -l {qcmd} C-m && sleep {a.wait} && tmux capture-pane -t {qname} -p"
        r = run_tmux_remote(host, script)
        if r.returncode != 0:
            die(f"exec over ssh failed: {(r.stderr or r.stdout or '').strip()}", 4)
        sys.stdout.write(r.stdout)
    else:
        check_tmux_local()
        r = tmux(None, "has-session", "-t", name)
        if r.returncode != 0:
            die(f"session {name} not running; start it first", 4)
        tmux(None, "send-keys", "-t", name, "-l", command, "C-m")
        time.sleep(a.wait)
        r = tmux(None, "capture-pane", "-t", name, "-p")
        if r.returncode != 0:
            die(f"capture-pane failed: {(r.stderr or '').strip()}", 4)
        sys.stdout.write(r.stdout)


def _local_sessions() -> list[tuple[str, str, str]]:
    r = tmux(None, "list-sessions",
             "-F", "#{session_name}\t#{session_pid}\t#{session_created}")
    if r.returncode != 0:
        return []
    out = []
    for line in (r.stdout or "").splitlines():
        parts = line.split("\t")
        if len(parts) == 3 and parts[0].startswith(PREFIX):
            out.append(parts)
    return out


def cmd_status(a: argparse.Namespace) -> None:
    check_tmux_local()
    reg = load_registry()
    rows = []
    for sname, pid, created in _local_sessions():
        e = reg.get(sname, {})
        rows.append({"session": sname, "repo": e.get("repo", "?"),
                     "pid": pid, "created": created, "host": ""})
    for sname, e in reg.items():
        if e.get("host"):
            rows.append({"session": sname, "repo": e.get("repo", "?"),
                         "pid": None, "created": e.get("created", "?"),
                         "host": e["host"], "note": "on server; not verified this run"})
    for row in rows:
        emit(row)
    emit({"ok": True, "count": len(rows)})


def _kill(reg: dict, name: str) -> None:
    host = find_entry(reg, name).get("host", "")
    if host:
        r = run_tmux_remote(host, " ".join(["tmux", "kill-session", "-t", shlex.quote(name)]))
        if r.returncode != 0:
            die(f"remote kill failed: {(r.stderr or r.stdout or '').strip()}", 4)
    else:
        check_tmux_local()
        r = tmux(None, "kill-session", "-t", name)
        if r.returncode != 0:
            die(f"session {name} not running: {(r.stderr or '').strip()}", 4)
    reg.pop(name, None)


def cmd_stop(a: argparse.Namespace) -> None:
    reg = load_registry()
    if a.all:
        if not a.yes:
            die("refusing to stop all agenv-* sessions without --yes", 5)
        check_tmux_local()
        for sname, _, _ in _local_sessions():
            _kill(reg, sname)
        for sname in [n for n in reg if find_entry(reg, n).get("host")]:
            _kill(reg, sname)
        save_registry(reg)
        emit({"ok": True, "stopped": "all agenv-* sessions"})
        return
    if not a.repo:
        die("stop needs --repo PATH or --all", 5)
    name = session_name(a.repo)
    _kill(reg, name)
    save_registry(reg)
    emit({"ok": True, "stopped": name})


def cmd_logs(a: argparse.Namespace) -> None:
    reg = load_registry()
    name = session_name(a.repo)
    host = find_entry(reg, name).get("host", "")
    if host:
        r = run_tmux_remote(
            host,
            " ".join(["tmux", "capture-pane", "-t", shlex.quote(name),
                      "-p", "-S", str(-a.lines), "-E", "-1"]),
        )
        if r.returncode != 0:
            die(f"remote capture failed: {(r.stderr or r.stdout or '').strip()}", 4)
        sys.stdout.write(r.stdout)
    else:
        check_tmux_local()
        r = tmux(None, "capture-pane", "-t", name, "-p",
                 "-S", str(-a.lines), "-E", "-1")
        if r.returncode != 0:
            die(f"session {name} not running: {(r.stderr or '').strip()}", 4)
        sys.stdout.write(r.stdout)


def cmd_ports(a: argparse.Namespace) -> None:
    reg = load_registry()
    name = session_name(a.repo)
    host = find_entry(reg, name).get("host", "")

    if host:
        die("ports needs lsof on the host; run `ssh " + host + " lsof -i` there.", 5)
    check_tmux_local()

    r = tmux(None, "list-panes", "-s", "-t", name, "-F", "#{pane_pid}")
    if r.returncode != 0:
        die(f"session {name} not running: {(r.stderr or '').strip()}", 4)
    pids = [p for p in (r.stdout or "").split() if p]
    if any(not p.isdigit() for p in pids):
        die("could not resolve pane pids for session " + name, 4)

    if shutil.which("lsof"):
        r = subprocess.run(
            ["lsof", "-nP", "-iTCP", "-sTCP:LISTEN", "-a", "-p", ",".join(pids)],
            capture_output=True, text=True,
        )
        for line in (r.stdout or "").splitlines():
            cols = line.split()
            if len(cols) < 9:
                continue
            if cols[0] == "COMMAND":
                continue
            # lsof columns: COMMAND PID USER FD TYPE DEVICE SIZE/OFF NODE NAME
            pid = cols[1]
            node = cols[8]  # e.g. *:3000 (LISTEN)
            port = node.split("->")[0].rsplit(":", 1)[-1]
            if port.isdigit():
                emit({"pid": pid, "port": port, "proto": "tcp"})
        emit({"ok": True, "pids": pids})
    elif shutil.which("ss"):
        pidset = set(pids)
        r = subprocess.run(["ss", "-Htlnp"], capture_output=True, text=True)
        for line in (r.stdout or "").splitlines():
            cols = line.split()
            if len(cols) < 4:
                continue
            port = cols[3].rsplit(":", 1)[-1]
            proc = " ".join(cols[4:])
            pid = None
            for tok in proc.split(","):
                m = re.search(r"pid=(\d+)", tok)
                if m:
                    pid = m.group(1)
                    break
            if pid in pidset:
                emit({"pid": pid, "port": port, "proto": "tcp"})
        emit({"ok": True, "pids": pids})
    else:
        die("neither lsof nor ss found; cannot list listeners.", 3)


def main() -> None:
    p = argparse.ArgumentParser(
        prog="cloud.py",
        description="Cloud-style per-repo tmux environments that outlive ZCode.",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("start", help="create a detached env session for a repo")
    sp.add_argument("--repo", required=True, help="repo path (local, or on the host with --host)")
    sp.add_argument("--host", default="", help="SSH USER@BOX; env lives on the server")
    sp.add_argument("--cmd", default="", help="optional shell command to run in the session")
    sp.set_defaults(func=cmd_start)

    ep = sub.add_parser("exec", help="run a command in the session, print the pane")
    ep.add_argument("--repo", required=True)
    ep.add_argument("command", nargs="+", help="command to send to the pane (usually after --)")
    ep.add_argument("--wait", type=float, default=1.5, help="seconds to wait before capture")
    ep.set_defaults(func=cmd_exec)

    tpp = sub.add_parser("status", help="list agenv-* sessions")
    tpp.set_defaults(func=cmd_status)

    kp = sub.add_parser("stop", help="kill a session")
    kp.add_argument("--repo")
    kp.add_argument("--all", action="store_true")
    kp.add_argument("--yes", action="store_true", help="required for --all")
    kp.set_defaults(func=cmd_stop)

    lp = sub.add_parser("logs", help="capture the pane history")
    lp.add_argument("--repo", required=True)
    lp.add_argument("-n", "--lines", type=int, default=50)
    lp.set_defaults(func=cmd_logs)

    pp = sub.add_parser("ports", help="list TCP listeners of the session's processes")
    pp.add_argument("--repo", required=True)
    pp.set_defaults(func=cmd_ports)

    a = p.parse_args()
    a.func(a)


if __name__ == "__main__":
    main()
