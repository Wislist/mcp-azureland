"""
MCP tools for ALAS configuration management.

Tools:
  - config_list:    List all available ALAS config files.
  - config_get:     Read config values.
  - config_set:     Set config values.
  - schedule_manage: Enable or disable scheduler tasks.
"""

from mcp_azureland.adapters.base import BaseGameAdapter
from mcp_azureland.managers.config import ConfigManager


def register_config_tools(mcp, adapter: BaseGameAdapter, cm: ConfigManager):
    """Register all config-related MCP tools on the server.

    Args:
        mcp: The MCP server instance (FastMCP).
        adapter: Game adapter (unused here, kept for symmetry).
        cm: ConfigManager for JSON config file access.
    """

    @mcp.tool()
    def config_list() -> str:
        """List all available ALAS configuration files.

        Returns:
            List of config names (without .json extension).
        """
        configs = cm.list_configs()
        if not configs:
            return "No configuration files found."
        return "Available configs:\n" + "\n".join(f"  - {c}" for c in configs)

    @mcp.tool()
    def config_get(config_name: str, key_path: str = "") -> str:
        """Read values from an ALAS config file.

        Args:
            config_name: Config name (e.g. "alas").
            key_path: Dot-separated path like "Hard.Scheduler.Enable".
                      Leave empty to see all top-level task sections.

        Returns:
            Config values as formatted text.
        """
        try:
            data = cm.load_config(config_name)
        except FileNotFoundError:
            return f"Config '{config_name}' not found. Use config_list to see available configs."

        if not key_path:
            # Show top-level keys with their Scheduler status
            lines = [f"Config: {config_name} ({len(data)} top-level sections)"]
            for section, content in sorted(data.items()):
                if isinstance(content, dict):
                    sched = content.get("Scheduler", {})
                    enabled = sched.get("Enable", "N/A")
                    next_run = sched.get("NextRun", "N/A")
                    lines.append(f"  [{section}] Enable={enabled}, NextRun={next_run}")
                else:
                    lines.append(f"  [{section}] = {content}")
            return "\n".join(lines)

        # Specific key path
        value = cm.get_value(config_name, key_path)
        if value is None:
            return f"Key '{key_path}' not found in config '{config_name}'."
        return f"{key_path} = {value}"

    @mcp.tool()
    def config_set(config_name: str, key_path: str, value: str) -> str:
        """Set a value in an ALAS config file.

        Modifies the JSON config directly and saves atomically.
        Common paths:
          - "Alas.Emulator.PackageName" — game package name
          - "Campaign.Name"            — map name (e.g. "12-4")
          - "Campaign.Event"           — event folder name
          - "Hard.Scheduler.Enable"    — true/false

        Args:
            config_name: Config name (e.g. "alas").
            key_path: Dot-separated path to the setting.
            value: New value. Strings "true"/"false" become booleans.

        Returns:
            Confirmation with old and new values.
        """
        try:
            old_value = cm.get_value(config_name, key_path)
        except FileNotFoundError:
            return f"Config '{config_name}' not found."

        try:
            cm.set_value(config_name, key_path, value)
        except Exception as e:
            return f"Error setting value: {e}"

        new_value = cm.get_value(config_name, key_path)
        return (
            f"Config updated: {config_name} / {key_path}\n"
            f"  Old: {old_value}\n"
            f"  New: {new_value}"
        )

    @mcp.tool()
    def schedule_manage(
        config_name: str, task_name: str, enable: bool, next_run: str = ""
    ) -> str:
        """Enable or disable a task in the ALAS scheduler.

        This controls which tasks run during the automation loop.
        Common task names: Daily, Hard, Research, Commission,
        Main, Event, Exercise, Meowfficer, Guild, etc.

        Args:
            config_name: Config name (e.g. "alas").
            task_name: Task name exactly as in config (e.g. "Hard").
            enable: True to enable the task, False to disable.
            next_run: Optional ISO datetime for next run (e.g. "2026-07-01T08:00:00").
                      Leave empty to keep current schedule.

        Returns:
            Confirmation message.
        """
        try:
            next_run_val = next_run if next_run else None
            cm.set_scheduler(config_name, task_name, enable, next_run_val)
        except FileNotFoundError:
            return f"Config '{config_name}' not found."
        except Exception as e:
            return f"Error managing schedule: {e}"

        status = "enabled" if enable else "disabled"
        msg = f"Task '{task_name}' {status} in config '{config_name}'."
        if next_run:
            msg += f" Next run: {next_run}"
        return msg
