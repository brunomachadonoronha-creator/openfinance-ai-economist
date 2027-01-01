"""Small tracked-file check for common credential patterns; not a full scanner."""

import re
import subprocess
from pathlib import Path


def main() -> int:
    paths = subprocess.check_output(["git", "ls-files", "-z"]).decode().split("\0")
    strong_patterns = (
        re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
        re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9_]{30,}|github_pat_[A-Za-z0-9_]{50,})\b"),
        re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
        re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_\-]{24,}\b"),
    )
    assignments = re.compile(
        r"""(?i)\b(?:PLUGGY_CLIENT_SECRET|FINANCE_API_KEY|API_KEY|CLIENT_SECRET|PASSWORD|ACCESS_TOKEN)\s*[:=]\s*["']?([A-Za-z0-9_./+=-]{12,})"""
    )
    placeholders = {"seu_client_secret_aqui", "seu_client_id_aqui",
                    "seu_item_id_da_conta_conectada", "synthetic-test-key-only",
                    "fake-secret-not-real", "synthetic-key"}
    failures = []
    for rel in paths:
        if not rel:
            continue
        path = Path(rel)
        if path.name == ".env" or (path.name.startswith(".env.") and path.name != ".env.example"):
            failures.append((rel, 0))
            continue
        if path.suffix.lower() in {".db", ".sqlite", ".sqlite3", ".pem", ".key"}:
            failures.append((rel, 0))
            continue
        if path.stat().st_size > 1_000_000:
            continue
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except (UnicodeDecodeError, OSError):
            continue
        for number, line in enumerate(lines, 1):
            if any(pattern.search(line) for pattern in strong_patterns):
                failures.append((rel, number))
            # Secret assignment must be a literal candidate, not a code name
            # referencing settings. Tests deliberately use exact synthetic values.
            for match in assignments.finditer(line):
                candidate = match.group(1)
                if candidate in placeholders:
                    continue
                if any(c.isdigit() for c in candidate) and len(candidate) >= 16:
                    failures.append((rel, number))
    for rel, line in failures:
        print(f"Possible credential or sensitive file: {rel}:{line}")  # never print the match
    if failures:
        return 1
    print("Tracked-file checks passed; common patterns only.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
