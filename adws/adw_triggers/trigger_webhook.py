#!/usr/bin/env -S uv run
# /// script
# dependencies = ["fastapi", "uvicorn", "python-dotenv", "pydantic"]
# ///

"""
GitHub Webhook Trigger - AI Developer Workflow (ADW)

FastAPI webhook endpoint that receives GitHub issue events and triggers ADW workflows.
Responds immediately to meet GitHub's 10-second timeout by launching workflows
in the background. Supports both standard and isolated workflows.

Usage: uv run trigger_webhook.py

Environment Requirements:
- PORT: Server port (default: 8001)
- All workflow requirements (GITHUB_PAT, etc.)
"""

import json
import os
import subprocess
import sys
import time
from typing import Optional
from fastapi import FastAPI, Request
from dotenv import load_dotenv
import uvicorn

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from adw_modules.utils import make_adw_id, setup_logger, get_safe_subprocess_env
from adw_modules.github import (
    make_issue_comment,
    get_github_env,
    get_repo_url,
    extract_repo_path,
    ADW_BOT_IDENTIFIER,
)
from adw_modules.workflow_ops import (
    extract_adw_info,
    canonicalize_workflow_name,
    AVAILABLE_ADW_WORKFLOWS,
)
from adw_modules.state import ADWState

# Load environment variables
load_dotenv()

# Configuration
# Port 0 = OS assigns a free port (allows multiple watchers in parallel)
PORT = int(os.getenv("PORT", "0"))
WEBHOOK_REPO = os.getenv("WEBHOOK_REPO", "")  # e.g. "owner/ProtechtAddin"

# Workflow launched when a project board task moves to "In progress" and the
# issue body doesn't request a specific adw_ workflow
PROJECT_BOARD_WORKFLOW = os.getenv("ADW_PROJECT_WORKFLOW", "adw_plan_build_iso")

# Bootstrap column: a card dropped INTO this Status option triggers a new
# one-shot app. Unset by default so most projects' trigger servers ignore it.
BOOTSTRAP_COLUMN = (os.getenv("ADW_BOOTSTRAP_COLUMN") or "").strip().lower()
BOOTSTRAP_WORKFLOW = os.getenv("ADW_BOOTSTRAP_WORKFLOW", "adw_one_shot")

# Dependent workflows that require existing worktrees
# These cannot be triggered directly via webhook
DEPENDENT_WORKFLOWS = [
    "adw_build_iso",
    "adw_test_iso",
    "adw_review_iso",
    "adw_document_iso",
    "adw_ship_iso",
]

# Status field value (case-insensitive) that triggers a project-board workflow
IN_PROGRESS_STATUS = "in progress"

# GitHub frequently delivers the same projects_v2_item status change more than
# once (and project automations can re-emit it). Without a guard, each delivery
# launches a separate workflow + worktree for the same issue. Track recently
# triggered project items and ignore repeats within this window.
PROJECT_DEDUP_WINDOW_SECONDS = int(os.getenv("ADW_PROJECT_DEDUP_WINDOW", "120"))
_recent_project_triggers: dict[str, float] = {}


def _already_triggered_recently(key: str) -> bool:
    """Check-and-record a project-move dedup key.

    Returns True if the same key fired within PROJECT_DEDUP_WINDOW_SECONDS
    (a duplicate delivery to ignore); otherwise records it and returns False.
    """
    if not key:
        return False
    now = time.monotonic()
    # Prune expired entries so the map can't grow unbounded.
    for expired in [
        k
        for k, ts in _recent_project_triggers.items()
        if now - ts > PROJECT_DEDUP_WINDOW_SECONDS
    ]:
        del _recent_project_triggers[expired]
    if key in _recent_project_triggers:
        return True
    _recent_project_triggers[key] = now
    return False

def resolve_project_item_issue(content_node_id: str) -> Optional[dict]:
    """Resolve a ProjectV2 item's content node id to its issue.

    projects_v2_item payloads only carry node ids, so look up the issue
    number, body, and repository via the GraphQL API.
    """
    if not content_node_id:
        return None

    query = """
    query($id: ID!) {
      node(id: $id) {
        ... on Issue {
          number
          body
          repository { nameWithOwner }
        }
      }
    }"""

    try:
        result = subprocess.run(
            ["gh", "api", "graphql", "-f", f"query={query}", "-f", f"id={content_node_id}"],
            capture_output=True,
            text=True,
            timeout=30,
            env=get_github_env(),
        )
        if result.returncode != 0:
            print(f"Failed to resolve project item {content_node_id}: {result.stderr}")
            return None
        node = json.loads(result.stdout).get("data", {}).get("node") or {}
        return node if node.get("number") else None
    except Exception as e:
        print(f"Error resolving project item {content_node_id}: {e}")
        return None


# Create FastAPI app
app = FastAPI(
    title="ADW Webhook Trigger", description="GitHub webhook endpoint for ADW"
)

print(f"Starting ADW Webhook Trigger (port={'auto' if PORT == 0 else PORT})")


@app.post("/gh-webhook")
async def github_webhook(request: Request):
    """Handle GitHub webhook events."""
    try:
        # Get event type from header
        event_type = request.headers.get("X-GitHub-Event", "")

        # Parse webhook payload
        payload = await request.json()

        # Filter by repository if WEBHOOK_REPO is set. Project board events
        # carry no repository field — their repo is checked after resolving
        # the issue from the item's content node id.
        repo_full_name = payload.get("repository", {}).get("full_name", "")
        if WEBHOOK_REPO and repo_full_name and repo_full_name != WEBHOOK_REPO:
            print(f"Ignoring webhook for repo {repo_full_name} (expected {WEBHOOK_REPO})")
            return {"status": "ignored", "reason": f"Wrong repo: {repo_full_name}"}

        # Extract event details
        action = payload.get("action", "")
        issue = payload.get("issue", {})
        issue_number = issue.get("number")

        print(
            f"Received webhook: event={event_type}, action={action}, issue_number={issue_number}"
        )

        workflow = None
        provided_adw_id = None
        model_set = None
        trigger_reason = ""
        content_to_check = ""

        # Check if this is an issue opened event
        if event_type == "issues" and action == "opened" and issue_number:
            issue_body = issue.get("body", "")
            content_to_check = issue_body

            # Ignore issues from ADW bot to prevent loops
            if ADW_BOT_IDENTIFIER in issue_body:
                print(f"Ignoring ADW bot issue to prevent loop")
                workflow = None
            # Check if body contains "adw_"
            elif "adw_" in issue_body.lower():
                # Use temporary ID for classification
                temp_id = make_adw_id()
                extraction_result = extract_adw_info(issue_body, temp_id)
                if extraction_result.has_workflow:
                    workflow = extraction_result.workflow_command
                    provided_adw_id = extraction_result.adw_id
                    model_set = extraction_result.model_set
                    trigger_reason = f"New issue with {workflow} workflow"

        # Check if this is an issue comment
        elif event_type == "issue_comment" and action == "created" and issue_number:
            comment = payload.get("comment", {})
            comment_body = comment.get("body", "")
            content_to_check = comment_body

            print(f"Comment body: '{comment_body}'")

            # Ignore comments from ADW bot to prevent loops
            if ADW_BOT_IDENTIFIER in comment_body:
                print(f"Ignoring ADW bot comment to prevent loop")
                workflow = None
            # Check if comment contains "adw_"
            elif "adw_" in comment_body.lower():
                # Use temporary ID for classification
                temp_id = make_adw_id()
                extraction_result = extract_adw_info(comment_body, temp_id)
                if extraction_result.has_workflow:
                    workflow = extraction_result.workflow_command
                    provided_adw_id = extraction_result.adw_id
                    model_set = extraction_result.model_set
                    trigger_reason = f"Comment with {workflow} workflow"

        # Check if this is a project board task moved to "In progress".
        # Only a genuine Status-field transition INTO "In progress" triggers
        # work — not edits to other fields (priority, assignee, etc.) and not
        # re-saves while the item is already In progress.
        elif event_type == "projects_v2_item" and action == "edited":
            item = payload.get("projects_v2_item", {})
            field_value = payload.get("changes", {}).get("field_value", {})
            field_name = (field_value.get("field_name") or "").strip()
            from_column = (field_value.get("from") or {}).get("name", "")
            to_column = (field_value.get("to") or {}).get("name", "")
            from_norm = (from_column or "").strip().lower()
            to_norm = (to_column or "").strip().lower()
            is_bootstrap = bool(BOOTSTRAP_COLUMN) and to_norm == BOOTSTRAP_COLUMN

            if field_name.lower() != "status":
                print(f'Ignoring project edit: changed field "{field_name}" is not Status')
            elif not is_bootstrap and to_norm != IN_PROGRESS_STATUS:
                print(f'Ignoring project move "{from_column}" -> "{to_column}"')
            elif from_norm == to_norm:
                print(f'Ignoring project edit: already "{to_column}" (not a transition)')
            elif item.get("content_type") != "Issue":
                print(
                    f"Ignoring project move: content_type={item.get('content_type')}"
                )
            elif _already_triggered_recently(
                ("bootstrap:" if is_bootstrap else "")
                + (item.get("content_node_id") or "")
            ):
                print(
                    f'Ignoring duplicate move into "{to_column}" for content '
                    f'{item.get("content_node_id")} (within {PROJECT_DEDUP_WINDOW_SECONDS}s)'
                )
            else:
                resolved = resolve_project_item_issue(item.get("content_node_id", ""))
                if not resolved:
                    print("Could not resolve project item to an issue")
                else:
                    issue_repo = resolved.get("repository", {}).get("nameWithOwner", "")
                    local_repo = extract_repo_path(get_repo_url())
                    issue_body = resolved.get("body") or ""
                    if issue_repo != local_repo:
                        print(
                            f"Ignoring project move: issue belongs to {issue_repo}, "
                            f"this trigger serves {local_repo}"
                        )
                    elif ADW_BOT_IDENTIFIER in issue_body:
                        print("Ignoring ADW bot issue to prevent loop")
                    else:
                        issue_number = resolved["number"]
                        content_to_check = issue_body
                        if is_bootstrap:
                            workflow = BOOTSTRAP_WORKFLOW
                            model_set = "base"
                        elif "adw_" in issue_body.lower():
                            temp_id = make_adw_id()
                            extraction_result = extract_adw_info(issue_body, temp_id)
                            if extraction_result.has_workflow:
                                workflow = extraction_result.workflow_command
                                provided_adw_id = extraction_result.adw_id
                                model_set = extraction_result.model_set
                        if not workflow and not is_bootstrap:
                            workflow = PROJECT_BOARD_WORKFLOW
                            model_set = "base"
                        trigger_reason = (
                            f'Task moved "{from_column}" -> "{to_column}" '
                            f"on project board (issue #{issue_number})"
                        )

        # Normalize to the canonical, filename-matching workflow name regardless
        # of the case it arrived in (classifier output, env var, etc.). This is
        # the last line of defense against launching a nonexistent script path
        # like "adw_sdlc_ZTE_iso.py" on a case-sensitive filesystem.
        if workflow:
            canonical_workflow = canonicalize_workflow_name(workflow)
            if not canonical_workflow:
                print(f"Ignoring unknown workflow '{workflow}' (no matching script)")
            workflow = canonical_workflow

        # Validate workflow constraints
        if workflow in DEPENDENT_WORKFLOWS:
            if not provided_adw_id:
                print(
                    f"{workflow} is a dependent workflow that requires an existing ADW ID"
                )
                print(f"Cannot trigger {workflow} directly via webhook without ADW ID")
                workflow = None
                # Post error comment to issue
                try:
                    make_issue_comment(
                        str(issue_number),
                        f"❌ Error: `{workflow}` is a dependent workflow that requires an existing ADW ID.\n\n"
                        f"To run this workflow, you must provide the ADW ID in your comment, for example:\n"
                        f"`{workflow} adw-12345678`\n\n"
                        f"The ADW ID should come from a previous workflow run (like `adw_plan_iso` or `adw_patch_iso`).",
                    )
                except Exception as e:
                    print(f"Failed to post error comment: {e}")

        if workflow:
            # Use provided ADW ID or generate a new one
            adw_id = provided_adw_id or make_adw_id()

            # If ADW ID was provided, update/create state file
            if provided_adw_id:
                # Try to load existing state first
                state = ADWState.load(provided_adw_id)
                if state:
                    # Update issue_number and model_set if state exists
                    state.update(issue_number=str(issue_number), model_set=model_set)
                else:
                    # Only create new state if it doesn't exist
                    state = ADWState(provided_adw_id)
                    state.update(
                        adw_id=provided_adw_id,
                        issue_number=str(issue_number),
                        model_set=model_set,
                    )
                state.save("webhook_trigger")
            else:
                # Create new state for newly generated ADW ID
                state = ADWState(adw_id)
                state.update(
                    adw_id=adw_id, issue_number=str(issue_number), model_set=model_set
                )
                state.save("webhook_trigger")

            # Set up logger
            logger = setup_logger(adw_id, "webhook_trigger")
            logger.info(
                f"Detected workflow: {workflow} from content: {content_to_check[:100]}..."
            )
            if provided_adw_id:
                logger.info(f"Using provided ADW ID: {provided_adw_id}")

            # Post comment to issue about detected workflow
            try:
                make_issue_comment(
                    str(issue_number),
                    f"🤖 ADW Webhook: Detected `{workflow}` workflow request\n\n"
                    f"Starting workflow with ID: `{adw_id}`\n"
                    f"Workflow: `{workflow}` 🏗️\n"
                    f"Model Set: `{model_set}` ⚙️\n"
                    f"Reason: {trigger_reason}\n\n"
                    f"Logs will be available at: `agents/{adw_id}/{workflow}/`",
                )
            except Exception as e:
                logger.warning(f"Failed to post issue comment: {e}")

            # Build command to run the appropriate workflow
            script_dir = os.path.dirname(os.path.abspath(__file__))
            adws_dir = os.path.dirname(script_dir)
            repo_root = os.path.dirname(adws_dir)  # Go up to repository root
            trigger_script = os.path.join(adws_dir, f"{workflow}.py")

            cmd = ["uv", "run", trigger_script, str(issue_number), adw_id]

            print(f"Launching {workflow} for issue #{issue_number}")
            print(f"Command: {' '.join(cmd)} (reason: {trigger_reason})")
            print(f"Working directory: {repo_root}")

            # Launch in background using Popen with filtered environment
            process = subprocess.Popen(
                cmd,
                cwd=repo_root,  # Run from repository root where .claude/commands/ is located
                env=get_safe_subprocess_env(),  # Pass only required environment variables
                start_new_session=True,
            )

            print(
                f"Background process started for issue #{issue_number} with ADW ID: {adw_id}"
            )
            print(f"Logs will be written to: agents/{adw_id}/{workflow}/execution.log")

            # Return immediately
            return {
                "status": "accepted",
                "issue": issue_number,
                "adw_id": adw_id,
                "workflow": workflow,
                "message": f"ADW {workflow} triggered for issue #{issue_number}",
                "reason": trigger_reason,
                "logs": f"agents/{adw_id}/{workflow}/",
            }
        else:
            print(
                f"Ignoring webhook: event={event_type}, action={action}, issue_number={issue_number}"
            )
            return {
                "status": "ignored",
                "reason": f"Not a triggering event (event={event_type}, action={action})",
            }

    except Exception as e:
        print(f"Error processing webhook: {e}")
        # Always return 200 to GitHub to prevent retries
        return {"status": "error", "message": "Internal error processing webhook"}


@app.get("/health")
async def health():
    """Health check endpoint - runs comprehensive system health check."""
    try:
        # Run the health check script
        script_dir = os.path.dirname(os.path.abspath(__file__))
        # Health check is in adw_tests, not adw_triggers
        health_check_script = os.path.join(
            os.path.dirname(script_dir), "adw_tests", "health_check.py"
        )

        # Run health check with timeout
        result = subprocess.run(
            ["uv", "run", health_check_script],
            capture_output=True,
            text=True,
            timeout=30,
            cwd=os.path.dirname(script_dir),  # Run from adws directory
        )

        # Print the health check output for debugging
        print("=== Health Check Output ===")
        print(result.stdout)
        if result.stderr:
            print("=== Health Check Errors ===")
            print(result.stderr)

        # Parse the output - look for the overall status
        output_lines = result.stdout.strip().split("\n")
        is_healthy = result.returncode == 0

        # Extract key information from output
        warnings = []
        errors = []

        capturing_warnings = False
        capturing_errors = False

        for line in output_lines:
            if "⚠️  Warnings:" in line:
                capturing_warnings = True
                capturing_errors = False
                continue
            elif "❌ Errors:" in line:
                capturing_errors = True
                capturing_warnings = False
                continue
            elif "📝 Next Steps:" in line:
                break

            if capturing_warnings and line.strip().startswith("-"):
                warnings.append(line.strip()[2:])
            elif capturing_errors and line.strip().startswith("-"):
                errors.append(line.strip()[2:])

        return {
            "status": "healthy" if is_healthy else "unhealthy",
            "service": "adw-webhook-trigger",
            "health_check": {
                "success": is_healthy,
                "warnings": warnings,
                "errors": errors,
                "details": "Run health_check.py directly for full report",
            },
        }

    except subprocess.TimeoutExpired:
        return {
            "status": "unhealthy",
            "service": "adw-webhook-trigger",
            "error": "Health check timed out",
        }
    except Exception as e:
        return {
            "status": "unhealthy",
            "service": "adw-webhook-trigger",
            "error": f"Health check failed: {str(e)}",
        }


if __name__ == "__main__":
    if PORT == 0:
        print("Starting server on auto-assigned port (port=0)")
    else:
        print(f"Starting server on http://0.0.0.0:{PORT}")
    print(f"Webhook endpoint: POST /gh-webhook")
    print(f"Health check: GET /health")

    uvicorn.run(app, host="0.0.0.0", port=PORT)
