#!/usr/bin/env -S uv run
# /// script
# dependencies = ["fastapi", "uvicorn", "python-dotenv", "pydantic"]
# ///

"""
GitHub Project Webhook Trigger - AI Developer Workflow (ADW)

FastAPI webhook endpoint that receives GitHub Projects V2 item events and triggers
ADW workflows when a task moves from "Todo" to "In Progress".
Responds immediately to meet GitHub's 10-second timeout by launching workflows
in the background. Supports both standard and isolated workflows.

Usage: uv run trigger_project_webhook.py

Environment Requirements:
- PORT: Server port (default: 8002)
- All workflow requirements (GITHUB_PAT, etc.)
"""

import os
import subprocess
import sys
import time
from fastapi import FastAPI, Request
from dotenv import load_dotenv
import uvicorn

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from adw_modules.utils import make_adw_id, setup_logger, get_safe_subprocess_env
from adw_modules.github import make_issue_comment, resolve_project_item_content, ADW_BOT_IDENTIFIER
from adw_modules.workflow_ops import extract_adw_info, AVAILABLE_ADW_WORKFLOWS
from adw_modules.state import ADWState

# Load environment variables
load_dotenv()

# Configuration
PORT = int(os.getenv("PORT", "0"))

# Status field value that triggers the workflow
IN_PROGRESS_STATUS = "in progress"

# Dependent workflows that require existing worktrees
DEPENDENT_WORKFLOWS = [
    "adw_build_iso",
    "adw_test_iso",
    "adw_review_iso",
    "adw_document_iso",
    "adw_ship_iso",
]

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


# Create FastAPI app
app = FastAPI(
    title="ADW Project Webhook Trigger",
    description="GitHub Projects V2 webhook endpoint for ADW",
)

print(f"Starting ADW Project Webhook Trigger (port={'auto' if PORT == 0 else PORT})")


def _extract_status_change(payload: dict) -> tuple[str | None, str | None]:
    """Extract the old and new status values from a projects_v2_item change payload.

    Returns (from_status, to_status) normalized to lowercase, or (None, None)
    if the change is not a status field update.
    """
    changes = payload.get("changes", {})
    field_value = changes.get("field_value", {})
    field_name = field_value.get("field_name", "")

    if field_name.lower() != "status":
        return None, None

    from_status = field_value.get("from", {})
    to_status = field_value.get("to", {})

    # Single-select fields have a "name" key
    from_name = from_status.get("name", "") if isinstance(from_status, dict) else str(from_status)
    to_name = to_status.get("name", "") if isinstance(to_status, dict) else str(to_status)

    return from_name.lower().strip(), to_name.lower().strip()



@app.post("/gh-project-webhook")
async def github_project_webhook(request: Request):
    """Handle GitHub Projects V2 webhook events."""
    try:
        event_type = request.headers.get("X-GitHub-Event", "")
        payload = await request.json()
        action = payload.get("action", "")

        print(f"Received project webhook: event={event_type}, action={action}")

        # We only care about projects_v2_item edited events (status field changes)
        if event_type != "projects_v2_item" or action != "edited":
            print(f"Ignoring project webhook: event={event_type}, action={action}")
            return {
                "status": "ignored",
                "reason": f"Not a project item edit (event={event_type}, action={action})",
            }

        # Check if this is a Todo -> In Progress transition
        from_status, to_status = _extract_status_change(payload)

        if from_status is None:
            print("Ignoring: not a status field change")
            return {"status": "ignored", "reason": "Not a status field change"}

        print(f"Status change detected: '{from_status}' -> '{to_status}'")

        if to_status != IN_PROGRESS_STATUS:
            print(f"Ignoring: not a transition to In Progress")
            return {
                "status": "ignored",
                "reason": f"Status change '{from_status}' -> '{to_status}' — target is not In Progress",
            }

        if from_status == IN_PROGRESS_STATUS:
            print("Ignoring: already In Progress (not a transition)")
            return {
                "status": "ignored",
                "reason": "Already In Progress — not a transition into In Progress",
            }

        # Resolve the linked issue/content via GraphQL
        project_item = payload.get("projects_v2_item", {})
        content_node_id = project_item.get("content_node_id")
        content_type = project_item.get("content_type", "")

        if not content_node_id:
            print("No content_node_id in project item — cannot trigger workflow")
            return {"status": "ignored", "reason": "Project item has no content_node_id"}

        # GitHub may deliver the same status change multiple times — only act once.
        if _already_triggered_recently(content_node_id):
            print(
                f"Ignoring duplicate In Progress move for {content_node_id} "
                f"(within {PROJECT_DEDUP_WINDOW_SECONDS}s)"
            )
            return {
                "status": "ignored",
                "reason": "Duplicate In Progress move within dedup window",
            }

        print(f"Resolving {content_type} content node: {content_node_id}")
        resolved = resolve_project_item_content(content_node_id)

        if not resolved or not resolved.get("number"):
            print("Could not resolve project item content to an issue/PR")
            return {"status": "ignored", "reason": "Failed to resolve project item content"}

        issue_number = resolved["number"]
        content_to_check = resolved.get("body", "")
        if content_type == "DraftIssue":
            content_to_check = resolved.get("title", "") + "\n" + content_to_check

        print(f"Todo->In Progress for issue #{issue_number}")

        workflow = None
        provided_adw_id = None
        model_set = None
        trigger_reason = ""

        # Ignore content from ADW bot to prevent loops
        if ADW_BOT_IDENTIFIER in content_to_check:
            print("Ignoring ADW bot content to prevent loop")
            return {"status": "ignored", "reason": "ADW bot content — loop prevention"}

        # Check if the issue body contains an ADW workflow reference
        if "adw_" in content_to_check.lower():
            temp_id = make_adw_id()
            extraction_result = extract_adw_info(content_to_check, temp_id)
            if extraction_result.has_workflow:
                workflow = extraction_result.workflow_command
                provided_adw_id = extraction_result.adw_id
                model_set = extraction_result.model_set
                trigger_reason = f"Project item moved to In Progress with {workflow} workflow"

        if not workflow:
            print(f"No ADW workflow found in issue #{issue_number} body")
            return {
                "status": "ignored",
                "reason": f"No ADW workflow detected in issue #{issue_number}",
            }

        # Validate workflow constraints
        if workflow in DEPENDENT_WORKFLOWS:
            if not provided_adw_id:
                print(f"{workflow} is a dependent workflow that requires an existing ADW ID")
                try:
                    make_issue_comment(
                        str(issue_number),
                        f"❌ Error: `{workflow}` is a dependent workflow that requires an existing ADW ID.\n\n"
                        f"To run this workflow, you must provide the ADW ID in the issue body, for example:\n"
                        f"`{workflow} adw-12345678`\n\n"
                        f"The ADW ID should come from a previous workflow run (like `adw_plan_iso` or `adw_patch_iso`).",
                    )
                except Exception as e:
                    print(f"Failed to post error comment: {e}")
                return {
                    "status": "error",
                    "reason": f"{workflow} requires an existing ADW ID",
                }

        # Use provided ADW ID or generate a new one
        adw_id = provided_adw_id or make_adw_id()

        # Create or update state
        if provided_adw_id:
            state = ADWState.load(provided_adw_id)
            if state:
                state.update(issue_number=str(issue_number), model_set=model_set)
            else:
                state = ADWState(provided_adw_id)
                state.update(
                    adw_id=provided_adw_id,
                    issue_number=str(issue_number),
                    model_set=model_set,
                )
            state.save("project_webhook_trigger")
        else:
            state = ADWState(adw_id)
            state.update(
                adw_id=adw_id, issue_number=str(issue_number), model_set=model_set
            )
            state.save("project_webhook_trigger")

        # Set up logger
        logger = setup_logger(adw_id, "project_webhook_trigger")
        logger.info(
            f"Detected workflow: {workflow} from project item move (issue #{issue_number})"
        )
        if provided_adw_id:
            logger.info(f"Using provided ADW ID: {provided_adw_id}")

        # Post comment to issue
        try:
            make_issue_comment(
                str(issue_number),
                f"🤖 ADW Project Webhook: Task moved to **In Progress** — detected `{workflow}` workflow\n\n"
                f"Starting workflow with ID: `{adw_id}`\n"
                f"Workflow: `{workflow}` 🏗️\n"
                f"Model Set: `{model_set}` ⚙️\n"
                f"Reason: {trigger_reason}\n\n"
                f"Logs will be available at: `agents/{adw_id}/{workflow}/`",
            )
        except Exception as e:
            logger.warning(f"Failed to post issue comment: {e}")

        # Build command to run the workflow
        script_dir = os.path.dirname(os.path.abspath(__file__))
        adws_dir = os.path.dirname(script_dir)
        repo_root = os.path.dirname(adws_dir)
        trigger_script = os.path.join(adws_dir, f"{workflow}.py")

        cmd = ["uv", "run", trigger_script, str(issue_number), adw_id]

        print(f"Launching {workflow} for issue #{issue_number}")
        print(f"Command: {' '.join(cmd)} (reason: {trigger_reason})")
        print(f"Working directory: {repo_root}")

        # Launch in background
        process = subprocess.Popen(
            cmd,
            cwd=repo_root,
            env=get_safe_subprocess_env(),
            start_new_session=True,
        )

        print(f"Background process started for issue #{issue_number} with ADW ID: {adw_id}")
        print(f"Logs will be written to: agents/{adw_id}/{workflow}/execution.log")

        return {
            "status": "accepted",
            "issue": issue_number,
            "adw_id": adw_id,
            "workflow": workflow,
            "message": f"ADW {workflow} triggered for issue #{issue_number} (project task moved to In Progress)",
            "reason": trigger_reason,
            "logs": f"agents/{adw_id}/{workflow}/",
        }

    except Exception as e:
        print(f"Error processing project webhook: {e}")
        return {"status": "error", "message": "Internal error processing webhook"}


@app.get("/health")
async def health():
    """Health check endpoint."""
    try:
        script_dir = os.path.dirname(os.path.abspath(__file__))
        health_check_script = os.path.join(
            os.path.dirname(script_dir), "adw_tests", "health_check.py"
        )

        result = subprocess.run(
            ["uv", "run", health_check_script],
            capture_output=True,
            text=True,
            timeout=30,
            cwd=os.path.dirname(script_dir),
        )

        print("=== Health Check Output ===")
        print(result.stdout)
        if result.stderr:
            print("=== Health Check Errors ===")
            print(result.stderr)

        output_lines = result.stdout.strip().split("\n")
        is_healthy = result.returncode == 0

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
            "service": "adw-project-webhook-trigger",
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
            "service": "adw-project-webhook-trigger",
            "error": "Health check timed out",
        }
    except Exception as e:
        return {
            "status": "unhealthy",
            "service": "adw-project-webhook-trigger",
            "error": f"Health check failed: {str(e)}",
        }


if __name__ == "__main__":
    if PORT == 0:
        print("Starting server on auto-assigned port (port=0)")
    else:
        print(f"Starting server on http://0.0.0.0:{PORT}")
    print(f"Project webhook endpoint: POST /gh-project-webhook")
    print(f"Health check: GET /health")

    uvicorn.run(app, host="0.0.0.0", port=PORT)
