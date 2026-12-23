# remote-tools

A toolbox of small scripts that Claude runs on this computer (Windows or Linux), usually through
Claude Code Remote Control (the user is on a phone or in a browser, not at the computer).

## Using tools
- Tools are in `tools/`, one Python file each. Run from the repo root: `uv run tools/<name>.py`
- Find tools by listing `tools/`; each supports `--help`. Prefer an existing tool to an ad-hoc command.

## Adding a tool
- Single file `tools/<verb_or_noun>.py`, using `argparse`, with a docstring that says what it does.
- Declare dependencies inline (PEP 723 `# /// script` header), so there is no shared environment.
- Must work on both Windows and Linux: use `pathlib`, pass `subprocess` a list (no `shell=True`), set
  `encoding="utf-8"` on text files, and prefer Python or a cross-platform package to OS commands.
  If a tool needs OS-specific code, branch on `sys.platform`; if it can't support one, exit with a clear error.
- No interactive prompts, GUI windows or pagers: nobody is at the computer to answer them.
- Print short, plain output that reads well on a phone. Errors go to stderr with a non-zero exit code.
- Anything that deletes, overwrites or sends data is a dry run unless `--yes` is passed.
- Run the tool once before calling it done, and say which OS it was not tested on.

## Secrets
Keep them in `.env` (gitignored). Never print or commit them.
