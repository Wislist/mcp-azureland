"""
AzurLaneAdapter — integrates AzurLaneAutoScript (ALAS) into MCP.

This adapter does NOT import or modify ALAS source code. It communicates
entirely through:
  - Subprocess: launch bridge/run_alas.py to execute ALAS tasks
  - Filesystem: read/write ALAS JSON config files
  - Log reading: tail ALAS log files for status monitoring

ALAS task categories (mapped from alas.py method names):
  daily     — Daily, Research, Commission, Tactical, Dorm, Meowfficer,
              Guild, Reward, Awaken, Shop, Shipyard, Gacha, Freebies,
              Minigame, PrivateQuarters, Exercise
  campaign  — Main, Main2, Main3, Event, Event2, Hard, SOS, WarArchives,
              Raid, GemsFarming, RaidDaily
  event     — EventA, EventB, EventC, EventD, EventSP, MaritimeEscort,
              Hospital, EventStory
  ops       — OpsiExplore, OpsiShop, OpsiDaily, OpsiAshAssist, etc.
  special   — Daemon, OpsiDaemon, Benchmark, GameManager, Coalition
"""

import os
from typing import Optional

from mcp_azureland.adapters.base import (
    AdapterInfo,
    BaseGameAdapter,
    TaskInfo,
)


# ---------------------------------------------------------------------------
# Task registry — all ALAS tasks with metadata
# ---------------------------------------------------------------------------

_TASKS: list[TaskInfo] = [
    # Daily tasks
    TaskInfo("Daily", "Daily Missions", "daily", "Run all daily missions"),
    TaskInfo("Research", "Research", "daily", "Collect and start research projects"),
    TaskInfo("Commission", "Commission", "daily", "Dispatch and collect commissions"),
    TaskInfo("Tactical", "Tactical Class", "daily", "Collect tactical class rewards"),
    TaskInfo("Dorm", "Dormitory", "daily", "Collect dorm food and morale"),
    TaskInfo("Meowfficer", "Meowfficer", "daily", "Manage meowfficer training"),
    TaskInfo("Guild", "Guild", "daily", "Guild operations and donations"),
    TaskInfo("Reward", "Rewards", "daily", "Collect mission and task rewards"),
    TaskInfo("Awaken", "Awaken", "daily", "Awaken shipgirls"),
    TaskInfo("ShopFrequent", "Shop (Frequent)", "daily", "Frequent shop purchases"),
    TaskInfo("ShopOnce", "Shop (Once)", "daily", "One-time shop purchases"),
    TaskInfo("Shipyard", "Shipyard", "daily", "Shipyard building"),
    TaskInfo("Gacha", "Gacha", "daily", "Daily gacha pull"),
    TaskInfo("Freebies", "Freebies", "daily", "Collect free items from shop"),
    TaskInfo("Minigame", "Minigame", "daily", "Play daily minigames"),
    TaskInfo("PrivateQuarters", "Private Quarters", "daily", "Manage private quarters"),
    TaskInfo("Exercise", "Exercise", "daily", "PvP exercises"),
    # Campaign tasks
    TaskInfo("Main", "Main Campaign (1)", "campaign", "Farm main campaign slot 1"),
    TaskInfo("Main2", "Main Campaign (2)", "campaign", "Farm main campaign slot 2"),
    TaskInfo("Main3", "Main Campaign (3)", "campaign", "Farm main campaign slot 3"),
    TaskInfo("Event", "Event Campaign (1)", "campaign", "Farm event campaign slot 1"),
    TaskInfo("Event2", "Event Campaign (2)", "campaign", "Farm event campaign slot 2"),
    TaskInfo("Hard", "Hard Mode", "campaign", "Farm hard mode maps"),
    TaskInfo("SOS", "SOS Missions", "campaign", "SOS rescue missions"),
    TaskInfo("WarArchives", "War Archives", "campaign", "Farm war archives maps"),
    TaskInfo("Raid", "Raid", "campaign", "Raid battles"),
    TaskInfo("RaidDaily", "Raid Daily", "campaign", "Daily raid participation"),
    TaskInfo("GemsFarming", "Gems Farming", "campaign", "Farming for gems"),
    # Event tasks
    TaskInfo("EventA", "Event Map A", "event", "Farm event map A"),
    TaskInfo("EventB", "Event Map B", "event", "Farm event map B"),
    TaskInfo("EventC", "Event Map C", "event", "Farm event map C"),
    TaskInfo("EventD", "Event Map D", "event", "Farm event map D"),
    TaskInfo("EventSP", "Event SP Map", "event", "Farm event SP map"),
    TaskInfo("MaritimeEscort", "Maritime Escort", "event", "Maritime escort missions"),
    TaskInfo("Hospital", "Hospital", "event", "Event hospital management"),
    TaskInfo("EventStory", "Event Story", "event", "Play event story chapters"),
    # Operation Siren tasks
    TaskInfo("OpsiExplore", "OpSi Explore", "ops", "Explore Operation Siren maps"),
    TaskInfo("OpsiShop", "OpSi Shop", "ops", "OpSi shop purchases"),
    TaskInfo("OpsiDaily", "OpSi Daily", "ops", "OpSi daily missions"),
    TaskInfo("OpsiAshAssist", "OpSi Ash Assist", "ops", "Ash beacon assists"),
    TaskInfo("OpsiAshBeacon", "OpSi Ash Beacon", "ops", "Ash beacon combat"),
    TaskInfo("OpsiObscure", "OpSi Obscure", "ops", "OpSi obscure zones"),
    TaskInfo("OpsiAbyssal", "OpSi Abyssal", "ops", "OpSi abyssal zones"),
    TaskInfo("OpsiStronghold", "OpSi Stronghold", "ops", "OpSi stronghold zones"),
    # Special tasks
    TaskInfo("Daemon", "Daemon", "special", "Background daemon for auto-restart"),
    TaskInfo("OpsiDaemon", "OpSi Daemon", "special", "Operation Siren daemon"),
    TaskInfo("Coalition", "Coalition", "special", "Coalition battle"),
    TaskInfo("CoalitionSP", "Coalition SP", "special", "Coalition SP battle"),
]


class AzurLaneAdapter(BaseGameAdapter):
    """Adapter for AzurLaneAutoScript (ALAS).

    Configure ALAS_PATH in config/server.yaml to point to the
    AzurLaneAutoScript project root directory.
    """

    info = AdapterInfo(
        game_id="azurlane",
        game_name="Azur Lane",
        description="Automation for Azur Lane via AzurLaneAutoScript (ALAS)",
        version="0.1.0",
    )

    def __init__(self, alas_path: str):
        """Initialize the AzurLane adapter.

        Args:
            alas_path: Absolute path to the AzurLaneAutoScript project root.
        """
        self.alas_path = os.path.abspath(alas_path)
        if not os.path.isdir(self.alas_path):
            raise FileNotFoundError(
                f"ALAS path not found: {self.alas_path}. "
                "Set the correct path in config/server.yaml."
            )

    # ------------------------------------------------------------------
    # Abstract method implementations
    # ------------------------------------------------------------------

    def list_tasks(self) -> list[TaskInfo]:
        """Return all registered ALAS tasks."""
        return _TASKS

    def build_run_command(
        self, config_name: str, mode: str, task_name: Optional[str] = None
    ) -> list[str]:
        """Build subprocess command to run ALAS via the bridge script.

        Args:
            config_name: ALAS config name (e.g. "alas").
            mode: "loop" for full scheduler, "task" for single run.
            task_name: Task name when mode is "task".

        Returns:
            Command: ["python", "<bridge>/run_alas.py", "alas", "run:daily"]
        """
        # Bridge script is sibling to this adapter file
        bridge_dir = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "bridge",
        )
        bridge_script = os.path.join(bridge_dir, "run_alas.py")

        if mode == "loop":
            return ["python", bridge_script, config_name, "loop", "--alas-path", self.alas_path]
        elif mode == "task":
            return [
                "python", bridge_script, config_name,
                f"run:{task_name}", "--alas-path", self.alas_path,
            ]
        else:
            raise ValueError(f"Unknown mode: {mode}")

    def get_config_dir(self) -> str:
        """ALAS config directory: <ALAS_PATH>/config."""
        return os.path.join(self.alas_path, "config")

    def get_log_dir(self, config_name: str) -> str:
        """ALAS log directory: <ALAS_PATH>/log/<config_name>."""
        return os.path.join(self.alas_path, "log", config_name)

    def get_screenshot_dir(self, config_name: str) -> Optional[str]:
        """ALAS error screenshot directory."""
        error_dir = os.path.join(self.alas_path, "log", "error")
        if os.path.isdir(error_dir):
            return error_dir
        return None
