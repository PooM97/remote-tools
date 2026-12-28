# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Restart tmux and the Claude Remote Control server in it, which reconnects MCP servers.

Stops the old Claude with Ctrl+C, removes its tmux session, then starts a new one.
The old one must go first: Claude Code allows one Remote Control server per folder.
To avoid being left with none, it checks that Claude is logged in before stopping
anything, and tries several times to start the new one.
`claude remote-control` brings back the conversations the old one was serving.
Safe to run from inside that tmux session: a detached process does the work and
writes the result to output/restart_claude.log. Needs tmux (Linux or macOS).
"""

import argparse
import os
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
LOG = REPO / "output" / "restart_claude.log"
READY_TEXT = "claude.ai/code"  # in the link Claude shows once it is connected
READY_TIMEOUT = 60
RETRY_WAITS = (0, 10, 30, 60, 120)  # seconds to wait before each try
SHELLS = {"sh", "bash", "zsh", "fish", "dash", "ksh"}


def tmux(*args: str, check: bool = False) -> subprocess.CompletedProcess:
    result = subprocess.run(["tmux", *args], capture_output=True, encoding="utf-8", errors="replace")
    if check and result.returncode:
        sys.exit(f"tmux {args[0]} failed: {result.stderr.strip()}")
    return result


def list_sessions() -> list[str]:
    return tmux("list-sessions", "-F", "#{session_name}").stdout.splitlines()


def busy_panes(session: str) -> list[str]:
    """Return the ids of panes running something other than an idle shell."""
    # "=name:" matches the exact session name, not a prefix of another one
    out = tmux("list-panes", "-s", "-t", f"={session}:", "-F", "#{pane_id} #{pane_current_command}").stdout
    panes = [line.split(" ", 1) for line in out.splitlines()]
    return [pane for pane, command in panes if command.lstrip("-") not in SHELLS]


def stop_programs(sessions: list[str]) -> None:
    """Press Ctrl+C in every busy pane, twice if needed, and wait for the programs to exit."""
    for _ in range(2):
        for session in sessions:
            for pane in busy_panes(session):
                tmux("send-keys", "-t", pane, "C-c")
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if not any(busy_panes(s) for s in sessions):
                return
            time.sleep(0.5)
    print("Some programs ignored Ctrl+C; killing them with tmux.")


def clean_env() -> dict[str, str]:
    """Drop what Claude, tmux and uv added, or a new tmux server would pass it to the new Claude."""
    env = {
        k: v for k, v in os.environ.items()
        if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_")) and k not in ("TMUX", "TMUX_PANE", "VIRTUAL_ENV")
    }
    if sys.prefix != sys.base_prefix:
        venv_bin = str(Path(sys.prefix) / "bin")
        env["PATH"] = os.pathsep.join(p for p in env["PATH"].split(os.pathsep) if p != venv_bin)
    return env


def logged_in() -> bool:
    try:
        result = subprocess.run(
            ["claude", "auth", "status"], stdin=subprocess.DEVNULL, capture_output=True, timeout=60
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def print_mcp_status(folder: Path) -> None:
    try:
        result = subprocess.run(
            ["claude", "mcp", "list"], cwd=folder, stdin=subprocess.DEVNULL,
            capture_output=True, encoding="utf-8", errors="replace", timeout=120,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        print(f"MCP: could not check ({type(error).__name__})")
        return
    if result.returncode:
        print(f"MCP: could not check (exit code {result.returncode})")
        return
    print("MCP servers:")
    for line in result.stdout.splitlines():
        # "name: command or URL - status". Leave out the middle: it can hold a token.
        if ": " in line and " - " in line:
            print(f"  {line.split(': ', 1)[0]}: {line.rsplit(' - ', 1)[1]}")


def start_claude(session: str, folder: Path, command: str) -> bool:
    """Start Claude in a new tmux session. Return whether it connected, printing its output if not."""
    # Type the command into a shell, so an error stays visible in tmux if Claude exits
    pane = tmux(
        "new-session", "-d", "-P", "-F", "#{pane_id}", "-s", session, "-c", str(folder), check=True
    ).stdout.strip()
    tmux("send-keys", "-t", pane, "-l", command, check=True)
    tmux("send-keys", "-t", pane, "Enter", check=True)
    deadline = time.monotonic() + READY_TIMEOUT
    while time.monotonic() < deadline:
        time.sleep(1)
        # -J joins wrapped lines, so a narrow window can't split the link
        screen = tmux("capture-pane", "-p", "-J", "-t", pane).stdout
        if READY_TEXT in screen and busy_panes(session):
            return True
    print(f"Claude did not connect within {READY_TIMEOUT}s. Its output:")
    print(tmux("capture-pane", "-p", "-J", "-t", pane).stdout.strip())
    return False


def remove_sessions(sessions: list[str]) -> None:
    stop_programs(sessions)
    for session in sessions:
        tmux("kill-session", "-t", f"={session}")
    print(f"Removed: {', '.join(sessions) or 'nothing was running'}")


def restart(args: argparse.Namespace, command: str) -> None:
    time.sleep(args.delay)  # let Claude send its reply before it is stopped
    print(time.strftime("Restart started %Y-%m-%d %H:%M:%S"))
    existing = list_sessions()
    old = existing if args.all else [s for s in existing if s == args.session]

    remove_sessions(old)
    for attempt, wait in enumerate(RETRY_WAITS, 1):
        time.sleep(wait or 1)  # a tmux server with no sessions left needs a moment to exit
        if start_claude(args.session, args.dir, command):
            break
        if attempt == len(RETRY_WAITS):
            sys.exit(f"FAIL: Claude did not start after {attempt} tries. See tmux session {args.session}.")
        print(f"Try {attempt} of {len(RETRY_WAITS)} failed; trying again.")
        remove_sessions([args.session])
    print(f"OK: Claude is running in tmux session {args.session}")
    print_mcp_status(args.dir)
    print("Done")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--session", default="rc", help="tmux session to restart (default: rc)")
    parser.add_argument("--name", default="remote-tools", help="Remote Control name (default: remote-tools)")
    parser.add_argument("--dir", type=Path, default=REPO, help="folder to start Claude in (default: this repo)")
    parser.add_argument("--all", action="store_true", help="kill every tmux session, not only --session")
    parser.add_argument("--delay", type=float, default=5, help="seconds to wait before stopping (default: 5)")
    parser.add_argument("--yes", action="store_true", help="do it; without this, only show what would happen")
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()

    if sys.platform == "win32":
        sys.exit("tmux does not run on Windows. Run this on the Linux or macOS computer (or in WSL).")
    # Check everything first: a failure after the kill would lock out a remote user
    for program in ("tmux", "claude"):
        if not shutil.which(program):
            sys.exit(f"{program} not found on PATH. Nothing was stopped.")
    args.dir = args.dir.expanduser().resolve()
    if not args.dir.is_dir():
        sys.exit(f"Folder not found: {args.dir}. Nothing was stopped.")
    if not args.session or set(args.session) & set(".:"):
        sys.exit("--session can't be empty or contain '.' or ':'. Nothing was stopped.")

    if not args.worker and not logged_in():
        sys.exit("Claude is not logged in, so a new one could not start. Run `claude auth login`. Nothing was stopped.")

    command = shlex.join(["claude", "remote-control", "--name", args.name])
    if sys.platform == "darwin":
        command = f"caffeinate -i {command}"  # keep the Mac awake, as in the README

    if args.worker:
        restart(args, command)
        return

    sessions = list_sessions()
    kill = sessions if args.all else [s for s in sessions if s == args.session]
    keep = [s for s in sessions if s not in kill]
    print(f"Start:  {command}")
    print(f"In:     {args.dir} (tmux session {args.session})")
    print(f"Remove: {', '.join(kill) or f'nothing ({args.session} is not running)'}")
    if keep:
        print(f"Keep:   {', '.join(keep)}")
    if not args.yes:
        print("Dry run. Add --yes to do it.")
        return

    LOG.parent.mkdir(exist_ok=True)
    with LOG.open("w", encoding="utf-8") as log:
        # A new session, so that killing tmux does not kill the worker too
        subprocess.Popen(
            [sys.executable, "-u", str(Path(__file__).resolve()), *sys.argv[1:], "--worker"],
            stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True, env=clean_env(),
        )
    print(f"Restarting in {args.delay:g}s. Claude will be offline for about a minute.")
    print(f"Result: {LOG}")


if __name__ == "__main__":
    main()
