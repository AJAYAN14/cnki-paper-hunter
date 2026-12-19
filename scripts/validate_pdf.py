#!/usr/bin/env python3
"""
Validate a downloaded PDF file and safely move/copy it into the target folder
with a sanitized `YYYY_Author_Title.pdf` filename (no silent overwrite).
"""

import argparse
import json
import re
import shutil
from pathlib import Path

INVALID_WIN_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
WHITESPACE_RE = re.compile(r"\s+")
MIN_PDF_BYTES = 10 * 1024  # 10 KB


def sanitize_part(text: str, max_len: int = 60) -> str:
    cleaned = INVALID_WIN_CHARS.sub("", text or "")
    cleaned = WHITESPACE_RE.sub("_", cleaned.strip()).strip(" ._")
    if len(cleaned) > max_len:
        cleaned = cleaned[:max_len].rstrip(" ._")
    return cleaned or "unknown"


def is_valid_pdf(path: Path) -> tuple[bool, str]:
    if not path.exists() or not path.is_file():
        return False, "file_not_found"
    size = path.stat().st_size
    if size <= MIN_PDF_BYTES:
        return False, f"file_too_small ({size} bytes <= {MIN_PDF_BYTES})"
    with path.open("rb") as f:
        header = f.read(5)
    if header != b"%PDF-":
        return False, f"invalid_pdf_header ({header!r})"
    return True, "ok"


def unique_dest(dest_dir: Path, stem: str, suffix: str = ".pdf") -> Path:
    candidate = dest_dir / f"{stem}{suffix}"
    counter = 2
    while candidate.exists():
        candidate = dest_dir / f"{stem}_{counter}{suffix}"
        counter += 1
    return candidate


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate and move/copy a downloaded CNKI PDF.")
    parser.add_argument("src", help="Source PDF path (e.g. from browser download dir)")
    parser.add_argument("dest_dir", help="Target directory chosen by user")
    parser.add_argument("--year", default="", help="Publication year (e.g. 2023)")
    parser.add_argument("--author", default="", help="First author name")
    parser.add_argument("--title", default="", help="Paper title")
    parser.add_argument("--copy", action="store_true", help="Copy instead of move")
    args = parser.parse_args()

    src = Path(args.src)
    valid, reason = is_valid_pdf(src)
    if not valid:
        print(json.dumps({"ok": False, "reason": reason, "src": str(src)}, ensure_ascii=False))
        return 1

    dest_dir = Path(args.dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)

    parts = []
    if args.year.strip():
        parts.append(sanitize_part(args.year.strip(), 10))
    if args.author.strip():
        parts.append(sanitize_part(args.author.strip(), 20))
    title_part = sanitize_part(args.title.strip() or src.stem, 50)
    parts.append(title_part)

    stem = "_".join(parts)
    dest = unique_dest(dest_dir, stem, ".pdf")

    if args.copy:
        shutil.copy2(src, dest)
    else:
        shutil.move(str(src), str(dest))

    print(
        json.dumps(
            {
                "ok": True,
                "reason": "ok",
                "path": str(dest),
                "size_bytes": dest.stat().st_size,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
