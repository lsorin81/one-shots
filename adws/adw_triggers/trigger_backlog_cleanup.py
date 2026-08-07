#!/usr/bin/env -S uv run
# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "schedule",
#     "python-dotenv",
#     "pydantic",
# ]
# ///

"""
Backlog cleanup trigger - AI Developer Workflow (ADW)

Periodically scans a GitHub Projects V2 board and deletes items that have
been sitting in the Backlog column for more than a configured number of days.

Deleting an item removes the card from the board only — issue/PR-backed
cards leave their underlying issue untouched, while draft cards are deleted
entirely.

Modes:
- default: run a cleanup cycle immediately, then repeat on a schedule
- --once: run a single cleanup cycle and exit (for a real system crontab)
- --dry-run: log what would be deleted without deleting anything
"""

import os
import signal
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import schedule
from dotenv import load_dotenv

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))
from adw_modules.github import fetch_project_items, delete_project_item

# Load environment variables from current or parent directories
load_dotenv()

# Configuration
CLEANUP_OWNER = os.getenv("ADW_BACKLOG_CLEANUP_OWNER", "lsorin81")
CLEANUP_PROJECT = os.getenv("ADW_BACKLOG_CLEANUP_PROJECT", "")
CLEANUP_COLUMN = (os.getenv("ADW_BACKLOG_CLEANUP_COLUMN") or "Backlog").strip().lower()
MAX_AGE_DAYS = int(os.getenv("ADW_BACKLOG_MAX_AGE_DAYS", "7"))
INTERVAL_HOURS = int(os.getenv("ADW_BACKLOG_CLEANUP_INTERVAL_HOURS", "24"))

# Graceful shutdown flag
shutdown_requested = False


def signal_handler(signum, frame):
    """Handle shutdown signals gracefully."""
    global shutdown_requested
    print(f"\nINFO: Received signal {signum}, initiating graceful shutdown...")
    shutdown_requested = True


def require_project_number() -> int:
    """Validate ADW_BACKLOG_CLEANUP_PROJECT or exit with a clear error."""
    if not CLEANUP_PROJECT.strip().isdigit():
        print(
            "ERROR: ADW_BACKLOG_CLEANUP_PROJECT must be set to the Projects V2 "
            f"project number (got: {CLEANUP_PROJECT!r})"
        )
        sys.exit(1)
    return int(CLEANUP_PROJECT.strip())


def item_age_days(item: dict, now: datetime) -> float | None:
    """Age of a project item in days from its createdAt, or None if unparseable."""
    created_at = item.get("createdAt")
    if not created_at:
        return None
    try:
        created = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
    except ValueError:
        return None
    return (now - created).total_seconds() / 86400


def describe_item(item: dict) -> str:
    """Human-readable identifier for logging."""
    title = item.get("title") or "(untitled)"
    number = item.get("number")
    return f"#{number} {title}" if number else title


def cleanup_stale_backlog_items(project_number: int, dry_run: bool) -> None:
    """Run one cleanup cycle: fetch, filter stale Backlog items, delete."""
    try:
        print(f"INFO: Starting backlog cleanup cycle (dry_run={dry_run})")
        now = datetime.now(timezone.utc)
        cutoff_age = float(MAX_AGE_DAYS)

        items = fetch_project_items(CLEANUP_OWNER, project_number)
        print(f"INFO: Fetched {len(items)} project items")

        backlog_items = [
            item for item in items
            if (item.get("status") or "").strip().lower() == CLEANUP_COLUMN
        ]
        print(f"INFO: {len(backlog_items)} items in '{CLEANUP_COLUMN}' column")

        deleted = 0
        failed = 0
        for item in backlog_items:
            age = item_age_days(item, now)
            if age is None:
                print(f"WARNING: Skipping {describe_item(item)} - missing/unparseable createdAt")
                continue
            if age < cutoff_age:
                continue

            print(f"INFO: Stale item: {describe_item(item)} ({age:.1f} days old)")
            if dry_run:
                print(f"INFO: [dry-run] Would delete {describe_item(item)}")
                continue

            if delete_project_item(CLEANUP_OWNER, project_number, item["id"]):
                print(f"INFO: Deleted {describe_item(item)}")
                deleted += 1
            else:
                failed += 1

        print(f"INFO: Cleanup cycle complete - deleted: {deleted}, failed: {failed}")
    except Exception as e:
        print(f"ERROR: Error during cleanup cycle: {e}")
        import traceback
        traceback.print_exc()


def main(dry_run: bool):
    """Run the cleanup on a schedule until shutdown is requested."""
    project_number = require_project_number()

    print(f"INFO: Starting ADW backlog cleanup trigger")
    print(f"INFO: Project: {CLEANUP_OWNER}/{project_number}, column: '{CLEANUP_COLUMN}'")
    print(f"INFO: Max age: {MAX_AGE_DAYS} days, interval: every {INTERVAL_HOURS} hours")

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    schedule.every(INTERVAL_HOURS).hours.do(
        cleanup_stale_backlog_items, project_number, dry_run
    )

    # Run initial cycle immediately
    cleanup_stale_backlog_items(project_number, dry_run)

    print(f"INFO: Entering main scheduling loop")
    while not shutdown_requested:
        schedule.run_pending()
        time.sleep(1)

    print(f"INFO: Shutdown complete")


if __name__ == "__main__":
    args = sys.argv[1:]

    if "--help" in args or "-h" in args:
        print(__doc__)
        print("\nUsage: ./trigger_backlog_cleanup.py [--once] [--dry-run]")
        print("\nEnvironment variables:")
        print("  ADW_BACKLOG_CLEANUP_PROJECT       - (Required) Projects V2 project number")
        print("  ADW_BACKLOG_CLEANUP_OWNER         - Org/user owning the project (default: lsorin81)")
        print("  ADW_BACKLOG_CLEANUP_COLUMN        - Status column to clean (default: Backlog)")
        print("  ADW_BACKLOG_MAX_AGE_DAYS          - Delete items older than this (default: 7)")
        print("  ADW_BACKLOG_CLEANUP_INTERVAL_HOURS - Hours between cycles (default: 24)")
        print("  GITHUB_PAT                        - GitHub token; needs the 'project' scope")
        print("\nCrontab example (daily at 3am):")
        print("  0 3 * * * cd <repo>/adws && uv run adw_triggers/trigger_backlog_cleanup.py --once")
        sys.exit(0)

    dry_run = "--dry-run" in args

    if "--once" in args:
        cleanup_stale_backlog_items(require_project_number(), dry_run)
        sys.exit(0)

    main(dry_run)
