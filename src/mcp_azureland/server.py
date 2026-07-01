"""
MCP AzureLand Server — main entry point.

Provides MCP tools for AI agents (OpenClaw, Hermes, Cursor, etc.)
to manage AzurLaneAutoScript and other game automation scripts.

Architecture:
  server.py (MCP stdio) → Adapter → Managers → ALAS (subprocess/filesystem)

Configuration:
  config/server.yaml sets the ALAS project path and server options.

Usage:
  python -m mcp_azureland.server
  # Or: mcp-azureland (if installed via pip)
"""

import os
import sys
import yaml
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from mcp_azureland.adapters.azurlane import AzurLaneAdapter
from mcp_azureland.managers.config import ConfigManager
from mcp_azureland.managers.monitor import MonitorManager
from mcp_azureland.managers.process import ProcessManager
from mcp_azureland.tools.config_tools import register_config_tools
from mcp_azureland.tools.monitor_tools import register_monitor_tools
from mcp_azureland.tools.process_tools import register_process_tools


# ---------------------------------------------------------------------------
# Configuration loading
# ---------------------------------------------------------------------------

def _find_project_root() -> str:
    """Find the mcp-azureland project root directory.

    Walks up from this file until it finds config/server.yaml.
    """
    current = Path(__file__).resolve().parent
    for _ in range(5):
        if (current / "config" / "server.yaml").exists():
            return str(current)
        current = current.parent
    # Fallback: assume standard layout
    return str(Path(__file__).resolve().parent.parent.parent)


def load_server_config() -> dict:
    """Load server configuration from config/server.yaml.

    Returns:
        Dict with keys: alas_path, log_level, server_name.
    """
    project_root = os.environ.get(
        "MCP_AZURELAND_ROOT",
        _find_project_root(),
    )
    config_path = os.path.join(project_root, "config", "server.yaml")

    if not os.path.isfile(config_path):
        # Return defaults — user must configure ALAS path
        return {
            "alas_path": os.path.join(project_root, "..", "AzurLaneAutoScript"),
            "log_level": "INFO",
            "server_name": "mcp-azureland",
        }

    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f) or {}

    # Expand relative paths
    if "alas_path" in config and not os.path.isabs(config["alas_path"]):
        config["alas_path"] = os.path.abspath(
            os.path.join(project_root, config["alas_path"])
        )

    return config


# ---------------------------------------------------------------------------
# Server bootstrap
# ---------------------------------------------------------------------------

def create_server() -> FastMCP:
    """Create and configure the MCP server with all tools registered.

    Returns:
        Configured FastMCP server instance ready to run.
    """
    # Load config
    config = load_server_config()
    alas_path = config.get("alas_path", "")
    server_name = config.get("server_name", "mcp-azureland")

    print(f"[mcp-azureland] Project root: {_find_project_root()}")
    print(f"[mcp-azureland] ALAS path: {alas_path}")

    # Initialize MCP server
    mcp = FastMCP(server_name)

    # Initialize adapter(s)
    # Currently only AzurLane is supported. Future games add adapters here.
    try:
        azurlane = AzurLaneAdapter(alas_path=alas_path)
    except FileNotFoundError as e:
        print(f"[mcp-azureland] WARNING: {e}")
        print("[mcp-azureland] The AzureLane adapter will not be available.")
        print("[mcp-azureland] Edit config/server.yaml to set the correct ALAS path.")
        azurlane = None

    if azurlane is None:
        # Create a minimal server with no tools — user can fix config
        return mcp

    # Initialize managers
    cm = ConfigManager(config_dir=azurlane.get_config_dir())
    pm = ProcessManager(adapter=azurlane)

    # MonitorManager factory (lazy per config_name)
    def get_monitor(config_name: str) -> MonitorManager:
        return MonitorManager(
            log_dir=azurlane.get_log_dir(config_name),
            screenshot_dir=azurlane.get_screenshot_dir(config_name),
        )

    # Register all MCP tools
    register_process_tools(mcp, azurlane, pm)
    register_config_tools(mcp, azurlane, cm)
    register_monitor_tools(mcp, azurlane, get_monitor)

    print(f"[mcp-azureland] Registered {len(_count_tools(mcp))} MCP tools")
    return mcp


def _count_tools(mcp: FastMCP) -> list:
    """Count registered tools (for logging)."""
    # FastMCP stores tools internally; we track via the registrations above
    return []  # Placeholder — actual count shown after registration


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    """Entry point: create server and run via stdio transport.

    This is the function called by `mcp-azureland` console script.
    """
    print("[mcp-azureland] Starting MCP AzureLand Server...")
    print("[mcp-azureland] Transport: stdio (JSON-RPC)")

    server = create_server()

    # Run the MCP server with stdio transport
    # AI agents connect via stdin/stdout JSON-RPC
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
