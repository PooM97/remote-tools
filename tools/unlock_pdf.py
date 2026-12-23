# /// script
# requires-python = ">=3.11"
# dependencies = ["pikepdf", "python-dotenv"]
# ///
"""Save a copy of a password-protected PDF without its password.

You must know the password: this tool does not guess or crack it. It tries no
password first, then --password, then each one in PDF_PASSWORD in .env
(comma-separated, so a password there can't contain a comma).
The original is never changed; the copy is saved as <name>_unlocked.pdf.
"""

import argparse
import sys
from pathlib import Path

import pikepdf
from dotenv import dotenv_values

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"
ENV_KEY = "PDF_PASSWORD"
SUFFIX = "_unlocked"


def load_passwords(given: str | None) -> list[tuple[str, str]]:
    """Return (label, password) pairs in the order to try them."""
    passwords = [("no password needed", "")]
    if given:
        passwords.append(("--password", given))
    # interpolate=False keeps a "$" in a password as it is
    value = dotenv_values(ENV_FILE, interpolate=False, encoding="utf-8").get(ENV_KEY) or ""
    entries = [p.strip() for p in value.split(",") if p.strip()]
    passwords += [(f"{ENV_KEY} #{n}", p) for n, p in enumerate(entries, 1)]
    return passwords


def find_pdfs(paths: list[Path]) -> list[Path]:
    """Expand folders to the PDFs directly inside them, leaving out earlier output."""
    found = []
    for path in paths:
        if path.is_dir():
            found += sorted(
                p for p in path.iterdir()
                if p.is_file() and p.suffix.lower() == ".pdf" and not p.stem.endswith(SUFFIX)
            )
        else:
            found.append(path)
    return found


def unlock(src: Path, out_dir: Path | None, passwords: list[tuple[str, str]], overwrite: bool) -> str:
    """Unlock one PDF and return a status line. Raises ValueError if it can't."""
    for label, password in passwords:
        try:
            pdf = pikepdf.open(src, password=password)
        except pikepdf.PasswordError:
            continue
        with pdf:
            if not pdf.is_encrypted:
                return f"SKIP {src.name}: not protected"
            dst = (out_dir or src.parent) / f"{src.stem}{SUFFIX}.pdf"
            if dst.exists() and not overwrite:
                raise ValueError(f"{dst} already exists (--yes to overwrite)")
            dst.parent.mkdir(parents=True, exist_ok=True)
            pdf.save(dst)  # saved without encryption unless asked otherwise
        return f"OK   {src.name} ({label})\n     -> {dst}"
    raise ValueError(f"no password worked ({len(passwords) - 1} tried)")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("paths", nargs="+", type=Path, help="PDF files, or folders of PDFs")
    parser.add_argument("--password", help="one-off password (visible in the chat; prefer .env)")
    parser.add_argument("--out", type=Path, help="folder for the copies (default: next to the original)")
    parser.add_argument("--yes", action="store_true", help="overwrite existing copies")
    args = parser.parse_args()

    for stream in (sys.stdout, sys.stderr):  # non-English file names on Windows
        stream.reconfigure(encoding="utf-8")

    pdfs = find_pdfs(args.paths)
    if not pdfs:
        sys.exit("No PDF files found.")
    passwords = load_passwords(args.password)
    failed = False
    for src in pdfs:
        try:
            print(unlock(src, args.out, passwords, args.yes), flush=True)
        except (OSError, ValueError, pikepdf.PdfError) as error:
            failed = True
            print(f"FAIL {src.name}: {error}", file=sys.stderr, flush=True)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
