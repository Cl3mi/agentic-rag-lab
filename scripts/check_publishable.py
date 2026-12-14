"""Publishing hygiene scan: secrets, tracked .env, large files and personal data in the
tracked tree and in the added lines of the whole git history.

Usage: uv run python scripts/check_publishable.py   (exit 1 when anything is found)
"""
from __future__ import annotations

import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

MAX_REGEX_BYTES = 5 * 1024 * 1024
MAX_FILE_BYTES = 20 * 1024 * 1024
PERSONAL_EMAIL = "claude3" + "@mci.edu"  # split so this file does not flag itself
EMAIL_OK_FILES = {"LICENSE", "README.md"}  # authorship only

PATTERNS = [
    ("private-key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("aws-key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("github-token", re.compile(r"ghp_[A-Za-z0-9]{36}")),
    ("hf-token", re.compile(r"hf_[A-Za-z0-9]{30,}")),
    ("openai-key", re.compile(r"sk-[A-Za-z0-9]{32,}")),
    ("api-key-value", re.compile(r"""(?:LANGSMITH|TAVILY|HUGGINGFACE)_API_KEY\s*=\s*([^\s"'\\]+)""")),
]

# Documented demo values; these are public by design (see README "Bekannte Grenzen").
ALLOWED_VALUES = {"Admin-Passw0rd!", "Electric-Inc-2026!", "wissen"}


@dataclass(frozen=True)
class Finding:
    kind: str
    where: str
    detail: str = ""


def _line_findings(line: str, path: str):
    for kind, pat in PATTERNS:
        m = pat.search(line)
        if not m:
            continue
        if kind == "api-key-value":
            value = m.group(1).strip("'\"")
            if not value or value in ALLOWED_VALUES or value.startswith(("${", "$")):
                continue
            yield kind, line.split("=")[0].strip()[-40:]  # never echo the value
            continue
        yield kind, kind
    if PERSONAL_EMAIL in line and Path(path).name not in EMAIL_OK_FILES:
        yield "personal-email", PERSONAL_EMAIL


def _git(repo: Path, *args: str) -> bytes:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True).stdout


def scan(repo: Path) -> list[Finding]:
    repo = Path(repo)
    findings: list[Finding] = []
    # (a) tracked files
    for rel in _git(repo, "ls-files", "-z").decode(errors="replace").split("\0"):
        if not rel:
            continue
        if Path(rel).name == ".env" or Path(rel).name.startswith(".env."):
            findings.append(Finding("tracked-env", f"tree:{rel}:0"))
        p = repo / rel
        if not p.is_file():
            continue
        size = p.stat().st_size
        if size > MAX_FILE_BYTES:
            findings.append(Finding("large-file", f"tree:{rel}:0", f"{size // (1024 * 1024)} MB"))
            continue
        if size > MAX_REGEX_BYTES:
            continue
        data = p.read_bytes()
        if b"\0" in data[:8192]:
            continue
        for n, line in enumerate(data.decode(errors="replace").splitlines(), 1):
            for kind, detail in _line_findings(line, rel):
                findings.append(Finding(kind, f"tree:{rel}:{n}", detail))
    # (b) added lines of all commits
    log = _git(repo, "log", "--all", "-p", "--no-color", "--diff-filter=AM", "-U0",
               "--no-ext-diff", "--format=commit %H").decode(errors="replace")
    sha = path = ""
    for line in log.splitlines():
        if line.startswith("commit ") and len(line) == 47:
            sha = line[7:19]
        elif line.startswith("+++ b/"):
            path = line[6:]
        elif line.startswith("+++ "):
            path = ""
        elif line.startswith("+"):
            for kind, detail in _line_findings(line[1:], path):
                f = Finding(kind, f"history:{sha}:{path}", detail)
                if f not in findings:
                    findings.append(f)
    # tracked-env in history
    for rel in _git(repo, "log", "--all", "--name-only", "--format=", "--diff-filter=AM").decode(
            errors="replace").splitlines():
        name = Path(rel).name
        if rel and (name == ".env" or name.startswith(".env.")):
            f = Finding("tracked-env", f"history:*:{rel}")
            if f not in findings:
                findings.append(f)
    return findings


def main() -> int:
    findings = scan(Path("."))
    for f in findings:
        print(f"{f.where}: {f.kind}" + (f" ({f.detail})" if f.detail else ""))
    print(f"{len(findings)} finding(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
