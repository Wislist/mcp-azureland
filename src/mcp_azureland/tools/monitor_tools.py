"""
MCP tools for ALAS runtime monitoring.

Tools:
  - alas_logs:       Read recent log output.
  - alas_screenshot: Get the latest error screenshot.
  - alas_statistics: Read farming statistics.
"""

from mcp_azureland.adapters.base import BaseGameAdapter
from mcp_azureland.managers.monitor import MonitorManager


def register_monitor_tools(
    mcp,
    adapter: BaseGameAdapter,
    get_monitor,
):
    """Register all monitor-related MCP tools on the server.

    Args:
        mcp: The MCP server instance (FastMCP).
        adapter: Game adapter for path resolution.
        get_monitor: Callable(config_name: str) -> MonitorManager.
    """

    @mcp.tool()
    def alas_logs(config_name: str, lines: int = 50) -> str:
        """Read the most recent log output from ALAS.

        Useful for checking progress, detecting errors, or verifying
        that the automation is working correctly.

        Args:
            config_name: ALAS config name.
            lines: Number of log lines to return (1-500, default 50).

        Returns:
            Recent log text.
        """
        monitor = get_monitor(config_name)
        logs = monitor.get_recent_logs(lines=lines)
        if not logs:
            return f"No logs found for config '{config_name}'. Is ALAS running?"
        return logs

    @mcp.tool()
    def alas_status_detail(config_name: str) -> str:
        """Get a detailed status summary from ALAS log output.

        Parses the log to extract: current task, errors, completion status.

        Args:
            config_name: ALAS config name.

        Returns:
            Status summary dict as formatted text.
        """
        monitor = get_monitor(config_name)
        summary = monitor.get_log_summary()

        lines = [f"Status for '{config_name}':"]
        lines.append(f"  Status:     {summary.get('status', 'unknown')}")
        lines.append(f"  Last task:  {summary.get('last_task', 'N/A')}")
        lines.append(f"  Last error: {summary.get('last_error', 'None')}")
        lines.append(f"  Lines read: {summary.get('lines_checked', 0)}")
        return "\n".join(lines)

    @mcp.tool()
    def alas_screenshot(config_name: str) -> str:
        """Get the most recent error screenshot from ALAS.

        Returns the screenshot as a base64-encoded PNG image.
        Only available if ALAS has encountered errors.

        Args:
            config_name: ALAS config name.

        Returns:
            Base64-encoded PNG image data, or a message if none available.
        """
        monitor = get_monitor(config_name)
        img = monitor.get_latest_screenshot()
        if img is None:
            return f"No screenshots available for config '{config_name}'."

        # Return as a markdown image (MCP clients can render this)
        return (
            f"Screenshot: {img['filename']} (timestamp: {img['timestamp']})\n"
            f"![screenshot](data:{img['mime_type']};base64,{img['data']})"
        )

    @mcp.tool()
    def alas_statistics(config_name: str) -> str:
        """Read ALAS farming statistics.

        Returns map clear counts, drop rates, and other metrics
        collected by ALAS during automation.

        Args:
            config_name: ALAS config name.

        Returns:
            Statistics data as formatted text.
        """
        monitor = get_monitor(config_name)
        stats = monitor.get_statistics()
        if stats is None:
            return f"No statistics available for config '{config_name}'."

        import json
        return json.dumps(stats, indent=2, ensure_ascii=False)
