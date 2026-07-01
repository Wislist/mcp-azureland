"""
MonitorManager — read ALAS runtime state without modifying source.

Provides access to:
  - Log files: tail recent log output for status monitoring.
  - Screenshots: latest error screenshots for visual inspection.
  - Statistics: ALAS statistics.json if available.

All communication is filesystem-only — no imports of ALAS code.
"""

import os
import base64
import json
from datetime import datetime
from typing import Optional


class MonitorManager:
    """Read-only access to ALAS runtime output files."""

    def __init__(self, log_dir: str, screenshot_dir: Optional[str] = None):
        """Initialize with paths to ALAS output directories.

        Args:
            log_dir: Path to ALAS log directory for a specific config.
            screenshot_dir: Path to ALAS error screenshot directory.
        """
        self.log_dir = os.path.abspath(log_dir) if os.path.isdir(log_dir) else None
        self.screenshot_dir = (
            os.path.abspath(screenshot_dir)
            if screenshot_dir and os.path.isdir(screenshot_dir)
            else None
        )

    # ------------------------------------------------------------------
    # Log reading
    # ------------------------------------------------------------------

    def get_recent_logs(self, lines: int = 50) -> str:
        """Read the most recent N lines from the ALAS log file.

        Args:
            lines: Number of lines to return (default 50, max 500).

        Returns:
            Recent log text, or empty string if no log file found.
        """
        lines = max(1, min(lines, 500))
        log_file = self._find_latest_log()
        if log_file is None:
            return ""

        try:
            with open(log_file, "r", encoding="utf-8", errors="replace") as f:
                all_lines = f.readlines()
                return "".join(all_lines[-lines:])
        except Exception:
            return ""

    def get_log_summary(self) -> dict:
        """Parse the log for a quick status summary.

        Looks for key patterns: task names, errors, completion markers.

        Returns:
            Dict with keys: last_task, last_error, total_tasks, status.
        """
        raw = self.get_recent_logs(lines=200)
        summary = {
            "last_task": None,
            "last_error": None,
            "status": "unknown",
            "lines_checked": len(raw.splitlines()),
        }

        for line in reversed(raw.splitlines()):
            # Detect task starts
            if "Scheduler: Start task" in line:
                summary["last_task"] = line.split("`")[-1].strip("`")
                break
            # Detect errors
            if "ERROR" in line or "CRITICAL" in line or "WARNING" in line:
                if summary["last_error"] is None:
                    summary["last_error"] = line.strip()
            # Detect exit reasons
            if "exited. Reason:" in line:
                summary["status"] = line.split("Reason:")[-1].strip()
                break

        if summary["last_task"] and summary["status"] == "unknown":
            summary["status"] = "running"
        elif summary["status"] == "Finish":
            summary["status"] = "completed"

        return summary

    # ------------------------------------------------------------------
    # Screenshot access
    # ------------------------------------------------------------------

    def get_latest_screenshot(self) -> Optional[dict]:
        """Get the most recent error screenshot as base64.

        Returns:
            Dict with keys: 'data' (base64 png), 'mime_type', 'filename',
            'timestamp'. None if no screenshots available.
        """
        if self.screenshot_dir is None:
            return None

        # ALAS saves screenshots in subfolders named by timestamp
        subdirs = sorted(
            [d for d in os.listdir(self.screenshot_dir)
             if os.path.isdir(os.path.join(self.screenshot_dir, d))],
            reverse=True,
        )
        if not subdirs:
            return None

        latest_dir = os.path.join(self.screenshot_dir, subdirs[0])
        png_files = sorted(
            [f for f in os.listdir(latest_dir) if f.endswith(".png")],
            reverse=True,
        )
        if not png_files:
            return None

        png_path = os.path.join(latest_dir, png_files[0])
        try:
            with open(png_path, "rb") as f:
                data = base64.b64encode(f.read()).decode("ascii")
            return {
                "data": data,
                "mime_type": "image/png",
                "filename": png_files[0],
                "timestamp": subdirs[0],
            }
        except Exception:
            return None

    # ------------------------------------------------------------------
    # Statistics
    # ------------------------------------------------------------------

    def get_statistics(self) -> Optional[dict]:
        """Read ALAS statistics.json if it exists.

        Returns:
            Statistics dict, or None if not found.
        """
        stats_path = os.path.join(
            os.path.dirname(self.log_dir) if self.log_dir else ".",
            "statistics.json",
        )
        if not os.path.isfile(stats_path):
            return None
        try:
            with open(stats_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return None

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _find_latest_log(self) -> Optional[str]:
        """Find the most recent ALAS log file.

        ALAS names logs like: alas.log or with date suffixes.
        """
        if self.log_dir is None:
            return None

        candidates = []
        if os.path.isfile(self.log_dir):
            # It's a file, not a directory
            return self.log_dir

        for fname in os.listdir(self.log_dir):
            if fname.endswith((".log", ".txt")):
                fpath = os.path.join(self.log_dir, fname)
                candidates.append((os.path.getmtime(fpath), fpath))

        if not candidates:
            return None

        # Return the most recently modified log file
        candidates.sort(reverse=True)
        return candidates[0][1]
