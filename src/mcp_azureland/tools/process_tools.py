"""
MCP tools for ALAS process management.

Tools:
  - alas_start:    Start the ALAS scheduler loop or run a single task.
  - alas_stop:     Stop a running ALAS process.
  - alas_status:   Get status of one or all ALAS processes.
  - alas_list_tasks: List all available automation tasks.
"""

from datetime import datetime

from mcp_azureland.adapters.base import BaseGameAdapter
from mcp_azureland.managers.process import ProcessManager


# ---------------------------------------------------------------------------
# Tool registration helpers
# ---------------------------------------------------------------------------

def register_process_tools(mcp, adapter: BaseGameAdapter, pm: ProcessManager):
    """Register all process-related MCP tools on the server.

    Args:
        mcp: The MCP server instance (FastMCP).
        adapter: Game adapter for task listing and command building.
        pm: ProcessManager for subprocess lifecycle.
    """

    game = adapter.info.game_id

    @mcp.tool()
    def alas_start(config_name: str, mode: str = "loop", task_name: str = "") -> str:
        """Start an ALAS process.

        Use mode="loop" to run the full automation scheduler.
        Use mode="task" with a task_name to run a single task once.

        Args:
            config_name: ALAS config name (e.g. "alas").
            mode: "loop" (scheduler) or "task" (single run).
            task_name: Task name when mode="task" (use alas_list_tasks to see options).

        Returns:
            Status message with PID and mode.
        """
        if mode not in ("loop", "task"):
            return f"Error: mode must be 'loop' or 'task', got '{mode}'"

        effective_task = task_name if mode == "task" else None

        try:
            info = pm.start(
                config_name=config_name,
                mode=mode,
                task_name=effective_task,
            )
            return (
                f"Process started: config='{info.config_name}', "
                f"PID={info.pid}, mode={info.mode}, "
                f"started_at={info.started_at.isoformat() if info.started_at else 'N/A'}"
            )
        except RuntimeError as e:
            return f"Error: {e}"
        except FileNotFoundError as e:
            return f"Error: {e}\nCheck that ALAS_PATH is configured correctly."
        except Exception as e:
            return f"Unexpected error: {type(e).__name__}: {e}"

    @mcp.tool()
    def alas_stop(config_name: str, force: bool = False) -> str:
        """Stop a running ALAS process.

        Args:
            config_name: ALAS config name to stop.
            force: If true, forcefully kill the process (no graceful shutdown).

        Returns:
            Status message.
        """
        try:
            info = pm.stop(config_name, force=force)
            return (
                f"Process stopped: config='{info.config_name}', "
                f"exit_code={info.exit_code}"
            )
        except Exception as e:
            return f"Error stopping process: {e}"

    @mcp.tool()
    def alas_status(config_name: str = "") -> str:
        """Get the status of ALAS processes.

        Args:
            config_name: Specific config name, or empty for all processes.

        Returns:
            Process status with PID, mode, and runtime info.
        """
        name = config_name if config_name else None
        infos = pm.status(config_name=name)

        if not infos:
            return "No ALAS processes found."

        lines = []
        for info in infos:
            runtime = ""
            if info.started_at and info.status == "running":
                elapsed = datetime.now() - info.started_at
                # Format elapsed time: Xh Ym Zs
                total_sec = int(elapsed.total_seconds())
                h, remainder = divmod(total_sec, 3600)
                m, s = divmod(remainder, 60)
                runtime = f", running for {h}h {m}m {s}s"
            lines.append(
                f"  [{info.game_id}] {info.config_name}: "
                f"status={info.status}, PID={info.pid}, "
                f"mode={info.mode}{runtime}"
            )

        return "ALAS processes:\n" + "\n".join(lines)

    @mcp.tool()
    def alas_list_tasks(category: str = "") -> str:
        """List all available automation tasks.

        Args:
            category: Filter by category ("daily", "campaign", "event", "ops", "special").
                      Leave empty for all tasks.

        Returns:
            List of tasks with IDs and descriptions.
        """
        tasks = adapter.list_tasks()
        if category:
            tasks = [t for t in tasks if t.category == category]

        if not tasks:
            cats = sorted(set(t.category for t in adapter.list_tasks()))
            return (
                f"No tasks found for category '{category}'. "
                f"Available categories: {', '.join(cats)}"
            )

        lines = [f"Available tasks ({len(tasks)} total):"]
        for t in tasks:
            lines.append(f"  [{t.category}] {t.task_id} — {t.display_name}: {t.description}")
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Standalone helpers (used by tools at runtime)
# ---------------------------------------------------------------------------

def _format_runtime(seconds: float) -> str:
    """Format elapsed seconds into human-readable string."""
    h, remainder = divmod(int(seconds), 3600)
    m, s = divmod(remainder, 60)
    parts = []
    if h:
        parts.append(f"{h}h")
    if m:
        parts.append(f"{m}m")
    parts.append(f"{s}s")
    return " ".join(parts)
