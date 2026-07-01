"""
ConfigManager — read and write ALAS JSON configuration files.

ALAS stores config as JSON files in <ALAS_PATH>/config/<name>.json.
Each file contains top-level keys matching task groups:

  {
    "Alas": { ... emulator settings ... },
    "General": { ... shared settings ... },
    "Daily": { "Scheduler": {"Enable": true, "NextRun": "..."} },
    "Hard":  { "Scheduler": {"Enable": false, "NextRun": "..."}, ... },
    ...
  }

ConfigManager provides safe read/write access with atomic writes to
avoid corrupting configs during ALAS runtime.
"""

import json
import os
import shutil
import tempfile
from typing import Any, Optional


class ConfigManager:
    """Manages ALAS JSON configuration files.

    Thread-safe writes via atomic rename. Paths derived from
    the adapter's config directory.
    """

    def __init__(self, config_dir: str):
        """Initialize with the path to ALAS config directory.

        Args:
            config_dir: Absolute path to <ALAS>/config/.
        """
        self.config_dir = os.path.abspath(config_dir)
        if not os.path.isdir(self.config_dir):
            raise FileNotFoundError(
                f"Config directory not found: {self.config_dir}"
            )

    # ------------------------------------------------------------------
    # Config file listing and reading
    # ------------------------------------------------------------------

    def list_configs(self) -> list[str]:
        """List all available ALAS config names.

        Returns:
            Sorted list of config names (without .json extension),
            excluding template files.
        """
        configs = []
        for fname in os.listdir(self.config_dir):
            if fname.endswith(".json") and not fname.startswith("template"):
                name = fname[:-5]  # strip ".json"
                configs.append(name)
        return sorted(configs)

    def load_config(self, config_name: str) -> dict:
        """Load a full config file.

        Args:
            config_name: Config name without extension (e.g. "alas").

        Returns:
            Parsed JSON dict.

        Raises:
            FileNotFoundError: If config file does not exist.
        """
        path = self._config_path(config_name)
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    def get_value(self, config_name: str, key_path: str) -> Any:
        """Get a single value from a config using dot-separated path.

        Args:
            config_name: Config name.
            key_path: Dot-separated path, e.g. "Daily.Scheduler.Enable".

        Returns:
            The value at that path, or None if not found.
        """
        data = self.load_config(config_name)
        keys = key_path.split(".")
        current = data
        for k in keys:
            if isinstance(current, dict) and k in current:
                current = current[k]
            else:
                return None
        return current

    # ------------------------------------------------------------------
    # Config writing
    # ------------------------------------------------------------------

    def set_value(
        self, config_name: str, key_path: str, value: Any
    ) -> None:
        """Set a single value and save the config atomically.

        Args:
            config_name: Config name.
            key_path: Dot-separated path, e.g. "Hard.Scheduler.Enable".
            value: New value (bool, str, int, etc.).
        """
        data = self.load_config(config_name)
        keys = key_path.split(".")

        # Navigate to the parent dict, creating intermediate dicts if needed
        current = data
        for k in keys[:-1]:
            if k not in current:
                current[k] = {}
            current = current[k]

        # Set the final key
        current[keys[-1]] = self._coerce_value(value)
        self._save_atomic(config_name, data)

    def set_scheduler(
        self, config_name: str, task_name: str, enable: bool,
        next_run: Optional[str] = None,
    ) -> None:
        """Enable or disable a task in the scheduler.

        This updates <TaskName>.Scheduler.Enable and optionally
        <TaskName>.Scheduler.NextRun.

        Args:
            config_name: Config name.
            task_name: Task name matching a top-level key (e.g. "Hard").
            enable: True to enable, False to disable.
            next_run: Optional ISO-format datetime string for next run.
        """
        data = self.load_config(config_name)

        if task_name not in data:
            data[task_name] = {}
        if "Scheduler" not in data[task_name]:
            data[task_name]["Scheduler"] = {}

        data[task_name]["Scheduler"]["Enable"] = enable
        if next_run is not None:
            data[task_name]["Scheduler"]["NextRun"] = next_run

        self._save_atomic(config_name, data)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _config_path(self, config_name: str) -> str:
        """Get the full path to a config JSON file."""
        return os.path.join(self.config_dir, f"{config_name}.json")

    def _save_atomic(self, config_name: str, data: dict) -> None:
        """Write config atomically to avoid corruption.

        Writes to a temp file, then renames over the target.
        """
        target = self._config_path(config_name)

        # Write to temp file in the same directory (same filesystem = safe rename)
        fd, tmp_path = tempfile.mkstemp(
            dir=self.config_dir, prefix=f".{config_name}.", suffix=".json"
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            # Atomic replace on same filesystem
            shutil.move(tmp_path, target)
        except Exception:
            # Clean up temp file on failure
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
            raise

    @staticmethod
    def _coerce_value(value: Any) -> Any:
        """Normalize a value for JSON storage.

        Converts string "true"/"false" to bool, numeric strings to int/float.
        """
        if isinstance(value, str):
            s = value.strip().lower()
            if s in ("true", "yes", "1"):
                return True
            if s in ("false", "no", "0"):
                return False
            # Try numeric conversion
            try:
                if "." in s:
                    return float(s)
                return int(s)
            except ValueError:
                pass
        return value


# ---------------------------------------------------------------------------
# Standalone helper
# ---------------------------------------------------------------------------

def merge_configs(base: dict, override: dict) -> dict:
    """Deep-merge two config dicts. Override values take precedence.

    Args:
        base: Base config dict.
        override: Override config dict (wins on conflict).

    Returns:
        New merged dict.
    """
    result = base.copy()
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = merge_configs(result[key], value)
        else:
            result[key] = value
    return result
