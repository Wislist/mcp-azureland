"""
BaseGameAdapter - abstract interface for game automation adapters.

Any game script (AzurLane, Arknights, Genshin, etc.) can be integrated
by implementing this interface. The MCP server discovers adapters and
exposes their tools automatically.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class AdapterInfo:
    """Metadata describing a game adapter.

    Attributes:
        game_id: Unique identifier, e.g. "azurlane", "arknights".
        game_name: Human-readable name, e.g. "Azur Lane".
        description: Short description of what the adapter does.
        version: Adapter version string.
    """
    game_id: str
    game_name: str
    description: str = ""
    version: str = "0.1.0"


@dataclass
class TaskInfo:
    """Describes a single automation task.

    Attributes:
        task_id: Internal task name matching ALAS command, e.g. "Daily", "Hard".
        display_name: Human-readable name, e.g. "Daily Missions".
        category: Grouping category, e.g. "daily", "campaign", "event".
        description: What this task does.
    """
    task_id: str
    display_name: str
    category: str = "general"
    description: str = ""


class BaseGameAdapter(ABC):
    """Abstract base for all game automation adapters.

    Subclasses must implement all abstract methods. The MCP server
    calls these methods to discover tasks, run operations, and
    monitor game state.

    Design principle: adapters Never modify the upstream project source.
    All communication goes through subprocess, filesystem, or network.
    """

    # Set in subclass
    info: AdapterInfo

    # ------------------------------------------------------------------
    # Abstract methods — must implement
    # ------------------------------------------------------------------

    @abstractmethod
    def list_tasks(self) -> list[TaskInfo]:
        """Return all available automation tasks for this game.

        Returns:
            List of TaskInfo objects describing each task.
        """
        ...

    @abstractmethod
    def build_run_command(
        self, config_name: str, mode: str, task_name: Optional[str] = None
    ) -> list[str]:
        """Build the subprocess command to launch a game script.

        Called by ProcessManager when starting a new process.

        Args:
            config_name: ALAS config name, e.g. "alas".
            mode: Run mode — "loop" for scheduler, "task" for single run.
            task_name: Task name when mode is "task", ignored for "loop".

        Returns:
            Command list ready for subprocess.Popen, e.g.
            ["python", "bridge/run_alas.py", "alas", "run:daily"]
        """
        ...

    @abstractmethod
    def get_config_dir(self) -> str:
        """Return the path to this game's JSON config directory.

        This is where ALAS stores its *.json config files.
        """
        ...

    @abstractmethod
    def get_log_dir(self, config_name: str) -> str:
        """Return the path to log files for a given config.

        Args:
            config_name: Config instance name.

        Returns:
            Absolute path to the log directory.
        """
        ...

    # ------------------------------------------------------------------
    # Optional hooks — override if needed
    # ------------------------------------------------------------------

    def on_config_change(self, config_name: str, changes: dict) -> None:
        """Called after config values are modified.

        Override to trigger reload or validation logic.

        Args:
            config_name: Config instance that changed.
            changes: Dict of {path: new_value} for changed keys.
        """
        pass

    def validate_config(self, config_name: str) -> bool:
        """Validate that a config file is well-formed.

        Args:
            config_name: Config instance name.

        Returns:
            True if config is valid.
        """
        return True

    def parse_log_line(self, line: str) -> dict:
        """Parse a single log line into structured data.

        Override to extract game-specific metrics (runs completed,
        drops obtained, etc.) from log output.

        Args:
            line: One line of log text.

        Returns:
            Dict with parsed fields, or empty dict if not parseable.
        """
        return {}

    def get_screenshot_dir(self, config_name: str) -> Optional[str]:
        """Return the path to screenshot storage directory.

        Override if the game script saves screenshots.

        Args:
            config_name: Config instance name.

        Returns:
            Absolute path to screenshot directory, or None.
        """
        return None
