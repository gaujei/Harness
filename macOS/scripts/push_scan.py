#!/usr/bin/env python3
"""Report potentially sensitive additions between two Git commits."""

import argparse
import codecs
import fnmatch
import os
import re
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path, PurePosixPath


ALLOWLIST = Path(__file__).with_name("push_scan_allow.txt")
OCTET = r"(?:25[0-5]|2[0-4][0-9]|[01]?[0-9]?[0-9])"
RULES = (
    ("api-token", re.compile(
        r"\b(?:(?:sk|pk|rk)-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9_-]{16,}|"
        r"glpat-[A-Za-z0-9_-]{12,}|AKIA[0-9A-Z]{16}(?![A-Za-z0-9_])|"
        r"xox[abprs]-[A-Za-z0-9-]*)"
    )),
    ("api-token", re.compile(r"(?i:\bBearer)[ \t]+(?P<value>[A-Za-z0-9._~+/=-]{20,})")),
    ("private-key", re.compile(r"\bBEGIN (?:[A-Za-z0-9][A-Za-z0-9 -]* )?PRIVATE KEY\b")),
    ("email", re.compile(
        r"(?<![\w.+%-])[A-Za-z0-9_+%-]+(?:\.[A-Za-z0-9_+%-]+)*@"
        r"(?:[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?\.)+[A-Za-z]{2,}\b"
    )),
    ("home-path", re.compile(r"(?:/(?:Users|home)/|[Cc]:\\Users\\)[\w.-]+")),
    ("private-ip", re.compile(
        rf"(?<![\w.])(?:10\.{OCTET}|192\.168|172\.(?:1[6-9]|2[0-9]|3[01]))"
        rf"\.{OCTET}\.{OCTET}(?!\w|\.[0-9])"
    )),
    ("secret-assignment", re.compile(
        r"(?P<key_quote>[\"']?)\b(?:password|passwd|secret|token|api_key)\b(?P=key_quote)"
        r"[ \t]*[:=][ \t]*(?P<value>"
        r'''"(?:\\.|[^"\\\r\n]){8,}"|'(?:\\.|[^'\\\r\n]){8,}'|'''
        r"[A-Za-z0-9_./+@%!?$#~=-]{8,})",
        re.IGNORECASE,
    )),
)
HUNK = re.compile(rb"^@@ -[0-9]+(?:,[0-9]+)? \+([0-9]+)(?:,([0-9]+))? @@")


def load_allowlist(path: Path) -> dict[str, list[str]]:
    rules = {name for name, _ in RULES}
    entries: dict[str, list[str]] = {}
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        fields = line.split("\t")
        if len(fields) != 3 or fields[0] not in rules or not all(field.strip() for field in fields):
            raise ValueError(f"invalid allowlist entry on line {number}")
        rule, pattern, _reason = fields
        entries.setdefault(rule, []).append(pattern)
    return entries


def git(repo: Path, *args: str) -> bytes:
    return subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, check=True,
    ).stdout


def added_lines(patch: bytes) -> Iterator[tuple[PurePosixPath, int, str]]:
    path = None
    remaining = 0
    number = 0
    for line in patch.split(b"\n"):
        # An added line can itself start with ++, so recognize hunk content first.
        if remaining and line.startswith((b"+", b" ")):
            if path is not None and line.startswith(b"+"):
                yield path, number, line[1:].decode("utf-8", errors="replace")
            number += 1
            remaining -= 1
        elif line.startswith(b"diff --git "):
            path = None
            remaining = 0
        elif not remaining and line.startswith(b"+++ "):
            # Git appends a tab to unquoted paths with spaces and C-quotes unusual bytes.
            name = line[4:].removesuffix(b"\t")
            if name.startswith(b'"'):
                name = codecs.escape_decode(name[1:-1])[0]
            path = PurePosixPath(os.fsdecode(name[2:])) if name.startswith(b"b/") else None
        elif hunk := HUNK.match(line):
            number = int(hunk[1])
            remaining = int(hunk[2] or b"1")


def scan(patch: bytes, excluded: set[str], allowlist: dict[str, list[str]]) -> int:
    blocked = allowed = 0
    for path, number, line in added_lines(patch):
        if excluded.intersection(path.parts[:-1]):
            continue
        display_path = str(path)
        if not display_path.isprintable():
            display_path = ascii(display_path)[1:-1]
        for rule, pattern in RULES:
            for match in pattern.finditer(line):
                value = match.groupdict().get("value", match.group()).strip("\"'")
                if any(fnmatch.fnmatchcase(str(path), glob) for glob in allowlist.get(rule, ())):
                    allowed += 1
                    status = "allowed"
                else:
                    blocked += 1
                    status = "unallowed"
                print(f"{display_path}:{number} {rule} {value[:3]}*** ({status})")
    print(f"Push scan: {blocked} unallowed, {allowed} allowed ({blocked + allowed} total)")
    return int(blocked > 0)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Allowlist patterns in push_scan_allow.txt are relative to the Git repository root.",
    )
    parser.add_argument("base_ref")
    parser.add_argument("head_ref", nargs="?", default="HEAD")
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--exclude-dir", action="append", default=[], metavar="NAME")
    args = parser.parse_args()

    try:
        base, head = (
            git(args.repo, "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}")
            .decode("ascii").strip()
            for ref in (args.base_ref, args.head_ref)
        )
        patch = git(
            args.repo, "-c", "core.quotePath=true", "diff", "-U0", "--no-color",
            "--no-ext-diff", "--no-textconv", "--no-relative", "--submodule=short",
            "--src-prefix=a/", "--dst-prefix=b/", f"{base}..{head}", "--",
        )
    except (OSError, subprocess.CalledProcessError):
        print("push_scan: Git could not read the requested commit range", file=sys.stderr)
        return 2

    try:
        allowlist = load_allowlist(ALLOWLIST)
    except (OSError, UnicodeError):
        print("push_scan: could not read the allowlist", file=sys.stderr)
        return 2
    except ValueError as error:
        print(f"push_scan: {error}", file=sys.stderr)
        return 2
    return scan(patch, set(args.exclude_dir), allowlist)


if __name__ == "__main__":
    sys.exit(main())
