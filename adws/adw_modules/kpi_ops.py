"""KPI tracking operations for ADW workflows.

Provides shared KPI tracking that can be called from both
the document phase (success) and the orchestrator (failure).
"""

import json
import logging
import os
import sys
from typing import Optional

from adw_modules.state import ADWState
from adw_modules.github import make_issue_comment
from adw_modules.workflow_ops import format_issue_message
from adw_modules.data_types import AgentTemplateRequest
from adw_modules.agent import execute_template


def track_agentic_kpis(
    issue_number: str,
    adw_id: str,
    state: ADWState,
    logger: logging.Logger,
    worktree_path: str,
    status: str = "✅ success",
) -> None:
    """Track agentic KPIs - never fails the main workflow.

    This is the core KPI tracking logic extracted from adw_document_iso.py.
    It builds an AgentTemplateRequest and calls execute_template.
    Does NOT include commit logic - that stays at the call site.

    Args:
        issue_number: GitHub issue number
        adw_id: ADW workflow ID
        state: ADW state object
        logger: Logger instance
        worktree_path: Path to the worktree
        status: Pipeline status (default "✅ success")
    """
    try:
        logger.info("Tracking agentic KPIs...")
        make_issue_comment(
            issue_number,
            format_issue_message(adw_id, "ops", "📊 Updating agentic KPIs"),
        )

        # Inject pipeline_status into the state data before passing to slash command
        state_data = dict(state.data)
        state_data["pipeline_status"] = status

        # Execute the track_agentic_kpis prompt
        kpi_request = AgentTemplateRequest(
            agent_name="kpi_tracker",
            slash_command="/track_agentic_kpis",
            args=[json.dumps(state_data, indent=2)],
            adw_id=adw_id,
            working_dir=worktree_path,
        )

        try:
            kpi_response = execute_template(kpi_request)

            if kpi_response.success:
                logger.info("Successfully updated agentic KPIs")
            else:
                logger.warning("Failed to update agentic KPIs - continuing anyway")
                make_issue_comment(
                    issue_number,
                    format_issue_message(
                        adw_id,
                        "kpi_tracker",
                        "⚠️ Failed to update agentic KPIs - continuing anyway",
                    ),
                )
        except Exception as e:
            logger.warning(f"Error executing KPI template: {e}")
            make_issue_comment(
                issue_number,
                format_issue_message(
                    adw_id,
                    "kpi_tracker",
                    "⚠️ Error tracking agentic KPIs - continuing anyway",
                ),
            )
    except Exception as e:
        # Catch-all to ensure we never fail the main workflow
        logger.warning(f"Unexpected error in track_agentic_kpis: {e}")


def track_kpi_on_failure(
    issue_number: str,
    adw_id: str,
    status: str,
) -> None:
    """Lightweight KPI tracking wrapper for pipeline failures.

    Loads state, resolves worktree path, and calls track_agentic_kpis.
    Triple-wrapped in try/except - can never crash the orchestrator.

    Args:
        issue_number: GitHub issue number
        adw_id: ADW workflow ID
        status: Pipeline failure status (e.g. "❌ failed_plan")
    """
    try:
        try:
            try:
                from adw_modules.utils import setup_logger

                logger = setup_logger(adw_id, "kpi_on_failure")

                # Load state (file exists because ensure_adw_id creates it)
                state = ADWState.load(adw_id, logger)

                if not state:
                    # State not found - create minimal state
                    logger.warning(f"No state found for {adw_id}, creating minimal state")
                    state = ADWState(adw_id)
                    state.data["issue_number"] = issue_number

                # Resolve worktree path (fall back to project root)
                worktree_path = state.get("worktree_path")
                if not worktree_path or not os.path.isdir(worktree_path):
                    # Fall back to project root (parent of adws/)
                    worktree_path = os.path.dirname(
                        os.path.dirname(os.path.abspath(__file__))
                    )

                track_agentic_kpis(
                    issue_number, adw_id, state, logger, worktree_path, status=status
                )
            except Exception as e:
                print(f"Warning: KPI tracking inner error: {e}")
        except Exception as e:
            print(f"Warning: KPI tracking middle error: {e}")
    except Exception as e:
        print(f"Warning: KPI tracking outer error: {e}")
