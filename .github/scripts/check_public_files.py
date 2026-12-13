#!/usr/bin/env python3
"""Check every tracked file for information that must not be published.

Stops the site from being published when it finds:
  - an author name left in the properties of a PDF, Office file or image
  - access keys, tokens or private keys
  - local paths of somebody's computer, private IP addresses, Google account IDs
  - HTML comments in the page sources (they are visible in this public repository)

Only the file name and the kind of problem are printed, never the value itself.
Usage: python3 .github/scripts/check_public_files.py   (needs: pip install pypdf)
"""
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import pypdf

TEXT_RULES = [
    ("手元のパス", re.compile(r"[/]Users[/][A-Za-z]|[/]home[/][a-z]|[A-Z]:\\Users\\")),
    ("鍵・トークン", re.compile(
        r"ghp_[A-Za-z0-9]{20,}|github[_]pat_[A-Za-z0-9_]{20,}|xox[baprs]-[A-Za-z0-9-]{10,}"
        r"|AKIA[0-9A-Z]{16}|-{5}BEGIN [A-Z ]*PRIVATE KEY")),
    ("Google アカウントの番号", re.compile(r"ouid=[0-9]+")),
    ("学内・社内の IP アドレス", re.compile(
        r"\b(?:10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])|192\.168)\.\d{1,3}\.\d{1,3}\b")),
]
IMAGE_RULE = re.compile(rb"[/]Users[/][A-Za-z]|[/]home[/][a-z]|[A-Z]:\\Users\\|<dc:creator>|Artist")
IMAGES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".tif", ".tiff"}
OFFICE = {".docx", ".xlsx", ".pptx"}


def check_pdf(path):
    try:
        pdf = pypdf.PdfReader(path)
        if pdf.metadata and str(pdf.metadata.get("/Author") or "").strip():
            yield "PDF の作成者欄に値がある"
        xmp = pdf.xmp_metadata
        if xmp and any(str(c or "").strip() for c in (xmp.dc_creator or [])):
            yield "PDF に埋め込まれた情報に作成者がある"
    except Exception:  # unreadable file: stop, because it cannot be checked
        yield "PDF として読めない"


def check_office(path):
    try:
        with zipfile.ZipFile(path) as z:
            core = z.read("docProps/core.xml").decode("utf-8", "replace")
        if re.search(r"<(?:dc:creator|cp:lastModifiedBy)>\s*[^<\s]", core):
            yield "作成者・最終更新者の欄に値がある"
    except KeyError:
        return
    except Exception:
        yield "Office のファイルとして読めない"


def check_text(path):
    text = path.read_bytes().decode("utf-8", "replace")
    for label, rule in TEXT_RULES:
        for n, line in enumerate(text.splitlines(), 1):
            if rule.search(line):
                yield f"{label}（{n} 行目）"
    if path.suffix == ".md" and path.parts[0].startswith("docs"):
        for n, line in enumerate(text.splitlines(), 1):
            if "<!--" in line:
                yield f"HTML コメント（{n} 行目）"


def main():
    names = subprocess.run(["git", "ls-files", "-z"], capture_output=True, check=True).stdout
    problems, count = [], 0
    for name in filter(None, names.decode("utf-8").split("\0")):
        path = Path(name)
        if not path.is_file():
            continue
        count += 1
        ext = path.suffix.lower()
        if ext == ".pdf":
            found = check_pdf(path)
        elif ext in OFFICE:
            found = check_office(path)
        elif ext in IMAGES:
            found = ["画像に作成者か手元のパスらしい情報がある"] if IMAGE_RULE.search(path.read_bytes()) else []
        else:
            found = check_text(path)
        problems += [(name, p) for p in found]
    for name, p in problems:
        print(f"::error file={name}::{p}")
    print(f"調べたファイル: {count} / 見つかった問題: {len(problems)}")
    return 1 if problems or not count else 0


if __name__ == "__main__":
    sys.exit(main())
