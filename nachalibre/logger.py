# File event logging compatible with NachaLibre's ScriptLog.log format.

from __future__ import annotations

from datetime import datetime
from pathlib import Path


class EventLogger:
    # Appends structured diagnostic events to the configured log file.

    def __init__(self, log_file: Path, launch_time: datetime | None = None, enabled: bool = True) -> None:
        # Keep the launch timestamp separate from each event timestamp so log entries can report how long the current NachaLibre run has been active.
        self.log_file = log_file
        self.launch_time = launch_time or datetime.now()
        self.enabled = enabled

    def log(self, event_type: str, message: str) -> None:
        # Append a formatted log block to "self.log_file" when enabled.
        if not self.enabled:
            return

        now = datetime.now()
        runtime_seconds = int((now - self.launch_time).total_seconds())
        entry = (
            "/=======================================================================\\\n"
            f"Log Type: {event_type}\n"
            f"Script Launched: {self.launch_time:%Y%m%d%H%M%S}\n"
            f"Log Timestamp: {now:%Y%m%d%H%M%S}\n"
            f"Script Runtime: {runtime_seconds} Seconds\n\n"
            "LogEntry:\n"
            f"{message}\n"
            "\\=======================================================================/\n\n"
        )
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        with self.log_file.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(entry)
