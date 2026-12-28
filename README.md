# remote-tools

Scripts that Claude can run on your computer, controlled from claude.ai/code or the Claude mobile app.

## Start

Requires [uv](https://docs.astral.sh/uv/) and Claude Code, logged in with a subscription account.

1. First time only: run `claude` in this folder and accept the trust prompt.
2. In this folder, run `claude remote-control --name remote-tools`.
3. Open the `remote-tools` session in claude.ai/code or the mobile app.

Keep the computer awake and the window open (or use tmux, below), or the session stops.

### Keep it running over SSH (Linux or macOS)

Use tmux so the session survives after you leave SSH.

1. Install it: `sudo apt install tmux` (Debian/Ubuntu), `sudo dnf install tmux` (Fedora) or `brew install tmux` (macOS).
2. Run `tmux new -s rc`, then start Remote Control in this folder as in step 2 above.
3. Press Ctrl+B, then D to detach. You can now `exit` SSH.

To return to it, run `tmux attach -t rc`. To stop it, run `tmux kill-session -t rc`.

To restart it, for example when an MCP server has disconnected, run `uv run tools/restart_claude.py --yes` or ask Claude to. It starts a new Claude, which reconnects the MCP servers, and removes the old tmux session `rc` only once the new one works. Then open the new `remote-tools` session. To get your old conversations back instead, add `--stop-first`; if Claude then fails to start, nothing is left running.

On macOS, start Remote Control with `caffeinate -i claude remote-control --name remote-tools` so the Mac does not go to sleep when idle. Closing a MacBook's lid can still put it to sleep.

## Tools

Run with `uv run tools/<name>.py --help`. Conventions for new tools are in [CLAUDE.md](CLAUDE.md).
