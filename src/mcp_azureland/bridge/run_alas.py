"""
Bridge script: launched as a subprocess by ProcessManager.

This script runs AzurLaneAutoScript (ALAS) WITHOUT importing it directly
into the MCP process. Instead, it:
  1. Receives the ALAS project path via --alas-path argument.
  2. Adds that path to sys.path at runtime.
  3. Imports and executes ALAS.

Usage:
  python run_alas.py <config_name> loop   [--alas-path <path>]
  python run_alas.py <config_name> run:<TaskName> [--alas-path <path>]

Exit codes:
  0  — Normal completion.
  1  — Python or import error.
  2  — ALAS path not found.
"""

import argparse
import os
import sys


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments for the bridge script."""
    parser = argparse.ArgumentParser(
        description="Bridge to run AzurLaneAutoScript from MCP"
    )
    parser.add_argument(
        "config_name",
        help="ALAS config name (e.g. 'alas')",
    )
    parser.add_argument(
        "mode",
        help="Run mode: 'loop' for full scheduler, 'run:TaskName' for single task",
    )
    parser.add_argument(
        "--alas-path",
        default=None,
        help="Path to AzurLaneAutoScript project root. "
             "Defaults to ALAS_PATH env var or '../AzurLaneAutoScript'",
    )
    return parser.parse_args()


def resolve_alas_path(arg_path: str) -> str:
    """Resolve the ALAS project root directory.

    Priority: CLI arg > ALAS_PATH env var > relative default.

    Args:
        arg_path: Value from --alas-path CLI argument.

    Returns:
        Absolute path to AzurLaneAutoScript directory.

    Raises:
        SystemExit: If the resolved path does not exist.
    """
    if arg_path:
        candidate = os.path.abspath(arg_path)
    else:
        candidate = os.environ.get(
            "ALAS_PATH",
            # Default: look for ALAS as a sibling of mcp-azureland
            os.path.abspath(
                os.path.join(os.path.dirname(__file__), "..", "..", "..", "..",
                             "AzurLaneAutoScript")
            ),
        )

    if not os.path.isdir(candidate):
        print(f"[bridge] ERROR: ALAS path not found: {candidate}", file=sys.stderr)
        print("[bridge] Set --alas-path or ALAS_PATH env var.", file=sys.stderr)
        sys.exit(2)

    return candidate


def main() -> None:
    """Entry point for the bridge subprocess."""
    args = parse_args()
    alas_path = resolve_alas_path(args.alas_path)

    # Inject ALAS into the Python path without modifying ALAS source
    sys.path.insert(0, alas_path)
    os.chdir(alas_path)

    print(f"[bridge] ALAS path: {alas_path}")
    print(f"[bridge] Config: {args.config_name}, Mode: {args.mode}")

    try:
        from alas import AzurLaneAutoScript
    except ImportError as e:
        print(f"[bridge] ERROR: Cannot import ALAS from {alas_path}: {e}",
              file=sys.stderr)
        sys.exit(1)

    alas = AzurLaneAutoScript(config_name=args.config_name)

    if args.mode == "loop":
        # Full scheduler loop — runs until stopped or error
        print(f"[bridge] Starting ALAS scheduler loop for '{args.config_name}'")
        alas.loop()
    elif args.mode.startswith("run:"):
        task_name = args.mode.split(":", 1)[1]
        print(f"[bridge] Running single task: {task_name}")
        # ALAS underscores method names: "Daily" -> "daily", "WarArchives" -> "war_archives"
        import inflection
        method_name = inflection.underscore(task_name)
        success = alas.run(method_name)
        print(f"[bridge] Task '{task_name}' completed. Success: {success}")
    else:
        print(f"[bridge] ERROR: Unknown mode: {args.mode}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
