"""
ProcessManager — manage ALAS subprocess lifecycle.

Launches, monitors, and terminates ALAS processes without importing
ALAS source code. Each process runs bridge/run_alas.py as a subprocess.

Windows-specific behaviors:
  - Uses subprocess.Popen with CREATE_NEW_PROCESS_GROUP for clean kills.
  - Falls back to taskkill /F /T for stubborn processes.
  - PID files track running instances across MCP server restarts.
"""

import os
import signal
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

from mcp_azureland.adapters.base import BaseGameAdapter


# ---------------------------------------------------------------------------
# Data types
# ---------------------------------------------------------------------------

@dataclass
class ProcessInfo:
    """Snapshot of a managed ALAS process.

    Attributes:
        config_name: ALAS config name.
        game_id: Game adapter ID (e.g. "azurlane").
        pid: OS process ID, or None if not running.
        mode: "loop" or "task:<name>".
        started_at: When the process was launched.
        status: "running", "stopped", "crashed", or "unknown".
        exit_code: Process exit code if stopped, else None.
    """
    config_name: str
    game_id: str
    pid: Optional[int] = None
    mode: str = "loop"
    started_at: Optional[datetime] = None
    status: str = "stopped"
    exit_code: Optional[int] = None


# ---------------------------------------------------------------------------
# Process manager
# ---------------------------------------------------------------------------

class ProcessManager:
    """Manages ALAS subprocess lifecycle.

    One ProcessManager handles one adapter (game). Each config instance
    maps to one subprocess.

    Windows-specific: uses CREATE_NEW_PROCESS_GROUP flag so we can
    signal the entire process tree.
    """

    # Constant: Windows-specific subprocess creation flag
    _CREATE_NEW_PROCESS_GROUP = 0x00000200 if sys.platform == "win32" else 0

    def __init__(self, adapter: BaseGameAdapter):
        """Initialize with a game adapter.

        Args:
            adapter: Game adapter that provides run commands and paths.
        """
        self.adapter = adapter
        self._processes: dict[str, ProcessInfo] = {}
        self._popen: dict[str, subprocess.Popen] = {}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def start(
        self, config_name: str, mode: str = "loop",
        task_name: Optional[str] = None,
    ) -> ProcessInfo:
        """Start an ALAS process.

        Args:
            config_name: ALAS config name.
            mode: "loop" for full scheduler, "task" for single run.
            task_name: Task name when mode is "task".

        Returns:
            ProcessInfo for the started process.

        Raises:
            RuntimeError: If a process with this config_name is already running.
        """
        # Check for existing process
        existing = self._processes.get(config_name)
        if existing and existing.status == "running":
            if self._is_alive(config_name):
                raise RuntimeError(
                    f"Process '{config_name}' is already running (PID {existing.pid})"
                )
            # Stale entry — process died but status wasn't updated
            existing.status = "stopped"

        # Build command via the adapter
        cmd = self.adapter.build_run_command(
            config_name=config_name, mode=mode, task_name=task_name
        )

        # Launch subprocess
        popen_kwargs: dict = {}
        if sys.platform == "win32":
            popen_kwargs["creationflags"] = self._CREATE_NEW_PROCESS_GROUP

        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            **popen_kwargs,
        )

        info = ProcessInfo(
            config_name=config_name,
            game_id=self.adapter.info.game_id,
            pid=proc.pid,
            mode=mode if mode == "loop" else f"task:{task_name}",
            started_at=datetime.now(),
            status="running",
        )

        self._processes[config_name] = info
        self._popen[config_name] = proc

        return info

    def stop(self, config_name: str, force: bool = False) -> ProcessInfo:
        """Stop a running ALAS process.

        Sends SIGTERM (or CTRL_BREAK_EVENT on Windows). Falls back to
        SIGKILL (or taskkill /F) if process doesn't exit within 5 seconds,
        or immediately if force=True.

        Args:
            config_name: Config name to stop.
            force: If True, skip graceful shutdown and force kill.

        Returns:
            Updated ProcessInfo.
        """
        info = self._processes.get(config_name)
        if not info or info.status != "running":
            return info or ProcessInfo(
                config_name=config_name,
                game_id=self.adapter.info.game_id,
                status="stopped",
            )

        proc = self._popen.get(config_name)
        if proc is None:
            info.status = "stopped"
            return info

        # Graceful termination
        if not force:
            self._terminate_graceful(proc)
        else:
            self._terminate_forceful(proc)

        # Wait and force if needed
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self._terminate_forceful(proc)
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                # Last resort — process is stuck
                pass

        info.status = "stopped"
        info.exit_code = proc.returncode
        return info

    def status(self, config_name: Optional[str] = None) -> list[ProcessInfo]:
        """Get status of one or all managed processes.

        Args:
            config_name: Specific config, or None for all.

        Returns:
            List of ProcessInfo objects. Empty if no processes found.
        """
        if config_name:
            info = self._processes.get(config_name)
            if info is None:
                # Not in our registry; try pid file
                return [self._check_orphan(config_name)]
            # Refresh live status
            if info.status == "running" and not self._is_alive(config_name):
                self._sync_dead_process(config_name)
            return [info]

        # Return all, refreshing live status
        results = []
        for name in list(self._processes.keys()):
            if self._processes[name].status == "running" and not self._is_alive(name):
                self._sync_dead_process(name)
            results.append(self._processes[name])
        return results

    def stop_all(self) -> list[ProcessInfo]:
        """Stop all running processes.

        Returns:
            List of ProcessInfo for all stopped processes.
        """
        results = []
        for name in list(self._processes.keys()):
            if self._processes[name].status == "running":
                results.append(self.stop(name))
        return results

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _is_alive(self, config_name: str) -> bool:
        """Check if a subprocess is still running."""
        proc = self._popen.get(config_name)
        if proc is None:
            return False
        return proc.poll() is None

    def _sync_dead_process(self, config_name: str) -> None:
        """Update status for a process that died externally."""
        info = self._processes.get(config_name)
        proc = self._popen.get(config_name)
        if info:
            info.status = "stopped"
        if proc:
            info.exit_code = proc.returncode if proc else None

    def _check_orphan(self, config_name: str) -> ProcessInfo:
        """Check if a process exists but wasn't started by this manager.

        Returns a ProcessInfo with status "unknown" if found via PID file.
        """
        pid_file = Path(tempfile.gettempdir()) / f"mcp_azureland_{config_name}.pid"
        if pid_file.exists():
            try:
                pid = int(pid_file.read_text().strip())
                # Check if PID is alive
                if sys.platform == "win32":
                    result = subprocess.run(
                        ["tasklist", "/FI", f"PID eq {pid}"],
                        capture_output=True, text=True,
                    )
                    if str(pid) in result.stdout:
                        return ProcessInfo(
                            config_name=config_name,
                            game_id=self.adapter.info.game_id,
                            pid=pid,
                            status="unknown",
                        )
                else:
                    os.kill(pid, 0)
                    return ProcessInfo(
                        config_name=config_name,
                        game_id=self.adapter.info.game_id,
                        pid=pid,
                        status="unknown",
                    )
            except (ValueError, OSError, ProcessLookupError):
                pid_file.unlink(missing_ok=True)

        return ProcessInfo(
            config_name=config_name,
            game_id=self.adapter.info.game_id,
            status="stopped",
        )

    # ------------------------------------------------------------------
    # Platform-specific termination
    # ------------------------------------------------------------------

    @staticmethod
    def _terminate_graceful(proc: subprocess.Popen) -> None:
        """Send graceful termination signal."""
        if sys.platform == "win32":
            # CTRL_BREAK_EVENT to the process group
            try:
                proc.send_signal(signal.CTRL_BREAK_EVENT)
            except (AttributeError, ValueError):
                proc.terminate()
        else:
            proc.terminate()

    @staticmethod
    def _terminate_forceful(proc: subprocess.Popen) -> None:
        """Force kill the process."""
        if sys.platform == "win32":
            # Use taskkill to kill the whole process tree
            try:
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                    capture_output=True,
                )
            except Exception:
                proc.kill()
        else:
            proc.kill()

    def cleanup(self) -> None:
        """Stop all processes and clean up PID files. Call on shutdown."""
        self.stop_all()
        for config_name in list(self._processes.keys()):
            pid_file = Path(tempfile.gettempdir()) / f"mcp_azureland_{config_name}.pid"
            pid_file.unlink(missing_ok=True)


import tempfile  # noqa: E402 — used by _check_orphan
