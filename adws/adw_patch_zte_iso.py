#!/usr/bin/env -S uv run
# /// script
# dependencies = ["python-dotenv", "pydantic"]
# ///

"""
ADW Patch ZTE Iso - Zero Touch Execution: patch workflow with automatic shipping

Usage: uv run adw_patch_zte_iso.py <issue-number> [adw-id]

For small changes that don't need test/review verification.

This script runs the patch pipeline with automatic shipping:
1. adw_patch_iso.py - Patch phase (plan + implement + commit + PR, isolated)
2. adw_ship_iso.py - Ship phase (approve & merge PR)

ZTE = Zero Touch Execution: The entire workflow runs to completion without
human intervention, automatically shipping code to production if all phases pass.

The scripts are chained together via persistent state (adw_state.json).
Each phase runs on the same git worktree with dedicated ports.
"""

import subprocess
import sys
import os
import time

# Add the parent directory to Python path to import modules
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from adw_modules.workflow_ops import ensure_adw_id
from adw_modules.github import make_issue_comment
from adw_modules.kpi_ops import track_kpi_on_failure

# Phase timeout defaults in seconds
PHASE_TIMEOUTS = {
    "patch": 30 * 60,  # 30 minutes
    "ship": 10 * 60,   # 10 minutes
}


def run_phase(cmd: list, phase_name: str, timeout: int) -> subprocess.CompletedProcess:
    """Run a phase subprocess with a timeout.

    Args:
        cmd: Command list to execute.
        phase_name: Human-readable phase name for logging.
        timeout: Timeout in seconds.

    Returns:
        CompletedProcess result.

    Raises:
        subprocess.TimeoutExpired: If the phase exceeds the timeout.
    """
    start = time.monotonic()
    print(f"Running: {' '.join(cmd)}")
    print(f"Timeout: {timeout // 60}m {timeout % 60}s")
    result = subprocess.run(cmd, timeout=timeout)
    elapsed = time.monotonic() - start
    print(f"Phase '{phase_name}' completed in {int(elapsed)}s (limit: {timeout}s)")
    return result


def main():
    """Main entry point."""
    if len(sys.argv) < 2:
        print("Usage: uv run adw_patch_zte_iso.py <issue-number> [adw-id]")
        print(
            "\n🚀 Zero Touch Execution: patch workflow with automatic shipping"
        )
        print(
            "\nFor small changes that don't need test/review verification."
        )
        print("\nThis runs:")
        print("  1. Patch (isolated)")
        print("  2. Ship (approve & merge PR) 🚢")
        print("\n⚠️  WARNING: This will automatically merge to main if the patch succeeds!")
        sys.exit(1)

    issue_number = sys.argv[1]
    adw_id = sys.argv[2] if len(sys.argv) > 2 else None

    # Ensure ADW ID exists with initialized state
    adw_id = ensure_adw_id(issue_number, adw_id)
    print(f"Using ADW ID: {adw_id}")

    # Post initial ZTE message
    try:
        make_issue_comment(
            issue_number,
            f"{adw_id}_ops: 🚀 **Starting Patch Zero Touch Execution**\n\n"
            "This workflow will automatically:\n"
            "1. 🩹 Patch the implementation\n"
            "2. 🚢 **Ship to production** (approve & merge PR)\n\n"
            "⚠️ Patch will be automatically merged if it succeeds!",
        )
    except Exception as e:
        print(f"Warning: Failed to post initial comment: {e}")

    # Get the directory where this script is located
    script_dir = os.path.dirname(os.path.abspath(__file__))

    # Run isolated patch with the ADW ID
    patch_cmd = [
        "uv",
        "run",
        os.path.join(script_dir, "adw_patch_iso.py"),
        issue_number,
        adw_id,
    ]
    print(f"\n=== ISOLATED PATCH PHASE ===")
    try:
        patch = run_phase(patch_cmd, "patch", PHASE_TIMEOUTS["patch"])
    except subprocess.TimeoutExpired:
        print(f"Isolated patch phase timed out after {PHASE_TIMEOUTS['patch']}s")
        try:
            make_issue_comment(
                issue_number,
                f"{adw_id}_ops: ❌ **ZTE Aborted** - Patch phase timed out after {PHASE_TIMEOUTS['patch'] // 60} minutes",
            )
        except:
            pass
        track_kpi_on_failure(issue_number, adw_id, "❌ timeout_patch")
        sys.exit(1)
    if patch.returncode != 0:
        print("Isolated patch phase failed")
        track_kpi_on_failure(issue_number, adw_id, "❌ failed_patch")
        sys.exit(1)

    # Run isolated ship with the ADW ID
    ship_cmd = [
        "uv",
        "run",
        os.path.join(script_dir, "adw_ship_iso.py"),
        issue_number,
        adw_id,
    ]
    print(f"\n=== ISOLATED SHIP PHASE (APPROVE & MERGE) ===")
    try:
        ship = run_phase(ship_cmd, "ship", PHASE_TIMEOUTS["ship"])
    except subprocess.TimeoutExpired:
        print(f"Isolated ship phase timed out after {PHASE_TIMEOUTS['ship']}s")
        try:
            make_issue_comment(
                issue_number,
                f"{adw_id}_ops: ❌ **ZTE Failed** - Ship phase timed out after {PHASE_TIMEOUTS['ship'] // 60} minutes\n\n"
                "Could not automatically approve and merge the PR in time.\n"
                "Please check the ship logs and merge manually if needed.",
            )
        except:
            pass
        track_kpi_on_failure(issue_number, adw_id, "❌ timeout_ship")
        sys.exit(1)
    if ship.returncode != 0:
        print("Isolated ship phase failed")
        try:
            make_issue_comment(
                issue_number,
                f"{adw_id}_ops: ❌ **ZTE Failed** - Ship phase failed\n\n"
                "Could not automatically approve and merge the PR.\n"
                "Please check the ship logs and merge manually if needed.",
            )
        except:
            pass
        track_kpi_on_failure(issue_number, adw_id, "❌ failed_ship")
        sys.exit(1)

    print(f"\n=== 🎉 ZERO TOUCH EXECUTION COMPLETED ===")
    print(f"ADW ID: {adw_id}")
    print(f"All phases completed successfully!")
    print(f"✅ Code has been shipped to production!")
    print(f"\nWorktree location: trees/{adw_id}/")
    print(f"To clean up: ./scripts/purge_tree.sh {adw_id}")

    try:
        make_issue_comment(
            issue_number,
            f"{adw_id}_ops: 🎉 **Patch Zero Touch Execution Complete!**\n\n"
            "✅ Patch phase completed\n"
            "✅ Ship phase completed\n\n"
            "🚢 **Code has been automatically shipped to production!**",
        )
    except:
        pass


if __name__ == "__main__":
    main()
