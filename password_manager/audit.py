"""Append-only security audit log for authentication and session events."""
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_AUDIT_FILE = "audit.log"


def _sanitize(text: str) -> str:
    """Strip CR/LF and pipe delimiters to prevent log-injection spoofing."""
    return text.replace("\r", " ").replace("\n", " ").replace("|", "/").strip()


def log_event(
    event: str,
    interface: str = "gui",
    details: str = "",
    path: str | Path = DEFAULT_AUDIT_FILE,
) -> None:
    """Append a timestamped authentication or session event without logging secrets."""
    log_path = Path(path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    safe_event = _sanitize(event)
    safe_iface = _sanitize(interface).upper()
    safe_details = _sanitize(details)
    line = f"{timestamp} | {safe_iface} | {safe_event}"
    if safe_details:
        line = f"{line} | {safe_details}"
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")


def read_events(path: str | Path = DEFAULT_AUDIT_FILE, limit: int = 100) -> list[str]:
    """Return up to ``limit`` most recent audit log lines, newest first."""
    log_path = Path(path)
    if not log_path.exists():
        return []
    lines = [line.strip() for line in log_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return list(reversed(lines[-limit:]))
