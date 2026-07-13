#!/usr/bin/env -S uv run
# /// script
# dependencies = ["python-dotenv", "pydantic"]
# ///

"""
ADW SDLC ZTE Iso - Zero Touch Execution: Complete SDLC with automatic shipping

Usage: uv run adw_sdlc_zte_iso.py <issue-number> [adw-id] [--skip-e2e] [--skip-resolution]

This script runs the complete ADW SDLC pipeline with automatic shipping:
1. adw_plan_iso.py - Planning phase (isolated)
2. adw_build_iso.py - Implementation phase (isolated)
3. adw_test_iso.py - Testing phase (isolated)
4. adw_review_iso.py - Review phase (isolated)
5. adw_document_iso.py - Documentation phase (isolated)
6. adw_ship_iso.py - Ship phase (approve & merge PR)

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
    "plan": 15 * 60,      # 15 minutes
    "build": 30 * 60,     # 30 minutes
    "test": 30 * 60,      # 30 minutes
    "review": 30 * 60,    # 30 minutes
    "document": 15 * 60,  # 15 minutes
    "ship": 10 * 60,      # 10 minutes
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
    # Check for flags
    skip_e2e = "--skip-e2e" in sys.argv
    skip_resolution = "--skip-resolution" in sys.argv

    # Remove flags from argv
    if skip_e2e:
        sys.argv.remove("--skip-e2e")
    if skip_resolution:
        sys.argv.remove("--skip-resolution")

    if len(sys.argv) < 2:
        print(
            "Usage: uv run adw_sdlc_zte_iso.py <issue-number> [adw-id] [--skip-e2e] [--skip-resolution]"
        )
        print("\n🚀 Zero Touch Execution: Complete SDLC with automatic shipping")
        print("\nThis runs the complete isolated Software Development Life Cycle:")
        print("  1. Plan (isolated)")
        print("  2. Build (isolated)")
        print("  3. Test (isolated)")
        print("  4. Review (isolated)")
        print("  5. Document (isolated)")
        print("  6. Ship (approve & merge PR) 🚢")
        print("\n⚠️  WARNING: This will automatically merge to main if all phases pass!")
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
            f"{adw_id}_ops: 🚀 **Starting Zero Touch Execution (ZTE)**\n\n"
            "This workflow will automatically:\n"
            "1. ✍️ Plan the implementation\n"
            "2. 🔨 Build the solution\n"
            "3. 🧪 Test the code\n"
            "4. 👀 Review the implementation\n"
            "5. 📚 Generate documentation\n"
            "6. 🚢 **Ship to production** (approve & merge PR)\n\n"
            "⚠️ Code will be automatically merged if all phases pass!",
        )
    except Exception as e:
        print(f"Warning: Failed to post initial comment: {e}")

    # Get the directory where this script is located
    script_dir = os.path.dirname(os.path.abspath(__file__))

    # Run isolated plan with the ADW ID
    plan_cmd = [
        "uv",
        "run",
        os.path.join(script_dir, "adw_plan_iso.py"),
        issue_number,
        adw_id,
    ]
    print(f"\n=== ISOLATED PLAN PHASE ===")
    try:
        plan = run_phase(plan_cmd, "plan", PHASE_TIMEOUTS["plan"])
    except subprocess.TimeoutExpired:
        print(f"Isolated plan phase timed out after {PHASE_TIMEOUTS['plan']}s")
        try:
            make_issue_comment(
                issue_number,
                f"{adw_id}_ops: ❌ **ZTE Aborted** - Plan phase timed out after {PHASE_TIMEOUTS['plan'] // 60} minutes",
            )
        except:
            pass
        track_kpi_on_failure(issue_number, adw_id, "❌ timeout_plan")
        sys.exit(1)
    if plan.returncode != 0:
        print("Isolated plan phase failed")
        track_kpi_on_failure(issue_number, adw_id, "❌ failed_plan")
        sys.exit(1)

    # Run isolated build with the ADW ID
    build_cmd = [
        "uv",
        "run",
        os.path.join(script_dir, "adw_build_iso.py"),
        issue_number,
        adw_id,
    ]
    print(f"\n=== ISOLATED BUILD PHASE ===")
    try:
        build = run_phase(build_cmd, "build", PHASE_TIMEOUTS["build"])
    except subprocess.TimeoutExpired:
        print(f"Isolated build phase timed out after {PHASE_TIMEOUTS['build']}s")
        try:
            make_issue_comment(
                issue_number,
                f"{adw_id}_ops: ❌ **ZTE Aborted** - Build phase timed out after {PHASE_TIMEOUTS['build'] // 60} minutes",
            )
        except:
            pass
        track_kpi_on_failure(issue_number, adw_id, "❌ timeout_build")
        sys.exit(1)
    if build.returncode != 0:
        print("Isolated build phase failed")
        track_kpi_on_failure(issue_number, adw_id, "❌ failed_build")
        sys.exit(1)

    # Run isolated test with the ADW ID
    # E2E tests are skipped by default in SDLC workflows.
    # Override with: ADW_RUN_E2E=true (--skip-e2e flag always wins)
    run_e2e = os.environ.get("ADW_RUN_E2E", "").lower() == "true"
    test_cmd = [
        "uv",
        "run",
        os.path.join(script_dir, "adw_test_iso.py"),
        issue_number,
        adw_id,
    ]
    if skip_e2e or not run_e2e:
        test_cmd.append("--skip-e2e")

    print(f"\n=== ISOLATED TEST PHASE ===")
    try:
        test = run_phase(test_cmd, "test", PHASE_TIMEOUTS["test"])
    except subprocess.TimeoutExpired:
        print(f"Isolated test phase timed out after {PHASE_TIMEOUTS['test']}s")
        try:
            make_issue_comment(
                issue_number,
                f"{adw_id}_ops: ❌ **ZTE Aborted** - Test phase timed out after {PHASE_TIMEOUTS['test'] // 60} minutes",
            )
        except:
            pass
        track_kpi_on_failure(issue_number, adw_id, "❌ timeout_test")
        sys.exit(1)
    if test.returncode != 0:
        print("Isolated test phase failed")
        # For ZTE, we should stop if tests fail
        try:
            make_issue_comment(
                issue_number,
                f"{adw_id}_ops: ❌ **ZTE Aborted** - Test phase failed\n\n"
                "Automatic shipping cancelled due to test failures.\n"
                "Please fix the tests and run the workflow again.",
            )
        except:
            pass
        track_kpi_on_failure(issue_number, adw_id, "❌ failed_test")
        sys.exit(1)

    # Run isolated review with the ADW ID
    review_cmd = [
        "uv",
        "run",
        os.path.join(script_dir, "adw_review_iso.py"),
        issue_number,
        adw_id,
    ]
    if skip_resolution:
        review_cmd.append("--skip-resolution")

    print(f"\n=== ISOLATED REVIEW PHASE ===")
    try:
        review = run_phase(review_cmd, "review", PHASE_TIMEOUTS["review"])
    except subprocess.TimeoutExpired:
        print(f"Isolated review phase timed out after {PHASE_TIMEOUTS['review']}s")
        try:
            make_issue_comment(
                issue_number,
                f"{adw_id}_ops: ❌ **ZTE Aborted** - Review phase timed out after {PHASE_TIMEOUTS['review'] // 60} minutes",
            )
        except:
            pass
        track_kpi_on_failure(issue_number, adw_id, "❌ timeout_review")
        sys.exit(1)
    if review.returncode != 0:
        print("Isolated review phase failed")
        try:
            make_issue_comment(
                issue_number,
                f"{adw_id}_ops: ❌ **ZTE Aborted** - Review phase failed\n\n"
                "Automatic shipping cancelled due to review failures.\n"
                "Please address the review issues and run the workflow again.",
            )
        except:
            pass
        track_kpi_on_failure(issue_number, adw_id, "❌ failed_review")
        sys.exit(1)

    # Run isolated documentation with the ADW ID
    document_cmd = [
        "uv",
        "run",
        os.path.join(script_dir, "adw_document_iso.py"),
        issue_number,
        adw_id,
    ]
    print(f"\n=== ISOLATED DOCUMENTATION PHASE ===")
    try:
        document = run_phase(document_cmd, "document", PHASE_TIMEOUTS["document"])
    except subprocess.TimeoutExpired:
        print(f"Isolated documentation phase timed out after {PHASE_TIMEOUTS['document']}s")
        # Documentation failure shouldn't block shipping
        print("WARNING: Documentation phase timed out but continuing with shipping")
        try:
            make_issue_comment(
                issue_number,
                f"{adw_id}_ops: ⚠️ Documentation phase timed out after {PHASE_TIMEOUTS['document'] // 60} minutes - continuing with shipping",
            )
        except:
            pass
        track_kpi_on_failure(issue_number, adw_id, "❌ timeout_document")
        document = None
    if document and document.returncode != 0:
        print("Isolated documentation phase failed")
        # Documentation failure shouldn't block shipping
        print("WARNING: Documentation phase failed but continuing with shipping")
        track_kpi_on_failure(issue_number, adw_id, "❌ failed_document")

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
            f"{adw_id}_ops: 🎉 **Zero Touch Execution Complete!**\n\n"
            "✅ Plan phase completed\n"
            "✅ Build phase completed\n"
            "✅ Test phase completed\n"
            "✅ Review phase completed\n"
            "✅ Documentation phase completed\n"
            "✅ Ship phase completed\n\n"
            "🚢 **Code has been automatically shipped to production!**",
        )
    except:
        pass


if __name__ == "__main__":
    main()
