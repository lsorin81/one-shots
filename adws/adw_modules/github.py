#!/usr/bin/env -S uv run
# /// script
# dependencies = ["python-dotenv", "pydantic"]
# ///

"""
GitHub Operations Module - AI Developer Workflow (ADW)

This module contains all GitHub-related operations including:
- Issue fetching and manipulation
- Comment posting
- Repository path extraction
- Issue status management
"""

import subprocess
import sys
import os
import json
from typing import Dict, List, Optional
from .data_types import GitHubIssue, GitHubIssueListItem, GitHubComment

# Bot identifier to prevent webhook loops and filter bot comments
ADW_BOT_IDENTIFIER = "[ADW-AGENTS]"


def get_github_env() -> Optional[dict]:
    """Get environment with GitHub token set up. Returns None if no GITHUB_PAT.
    
    Subprocess env behavior:
    - env=None → Inherits parent's environment (default)
    - env={} → Empty environment (no variables)
    - env=custom_dict → Only uses specified variables
    
    So this will work with gh authentication:
    # These are equivalent:
    result = subprocess.run(cmd, capture_output=True, text=True)
    result = subprocess.run(cmd, capture_output=True, text=True, env=None)
    
    But this will NOT work (no PATH, no auth):
    result = subprocess.run(cmd, capture_output=True, text=True, env={})
    """
    github_pat = os.getenv("GITHUB_PAT")
    if not github_pat:
        return None
    
    # Only create minimal env with GitHub token
    env = {
        "GH_TOKEN": github_pat,
        "PATH": os.environ.get("PATH", ""),
    }
    return env


def get_repo_url() -> str:
    """Get GitHub repository URL from git remote."""
    try:
        result = subprocess.run(
            ["git", "remote", "get-url", "origin"],
            capture_output=True,
            text=True,
            check=True,
        )
        return result.stdout.strip()
    except subprocess.CalledProcessError:
        raise ValueError(
            "No git remote 'origin' found. Please ensure you're in a git repository with a remote."
        )
    except FileNotFoundError:
        raise ValueError("git command not found. Please ensure git is installed.")


def extract_repo_path(github_url: str) -> str:
    """Extract owner/repo from a GitHub remote URL.

    Handles HTTPS (https://github.com/owner/repo[.git]), SSH
    (git@github.com:owner/repo[.git]), and ssh:// (ssh://git@github.com/owner/repo[.git])
    remote formats, with or without a trailing .git.
    """
    path = github_url.strip()
    if path.startswith("https://github.com/"):
        path = path[len("https://github.com/"):]
    elif path.startswith("ssh://"):
        # ssh://git@github.com/owner/repo
        path = path.split("github.com/", 1)[-1]
    elif path.startswith("git@github.com:"):
        path = path[len("git@github.com:"):]
    if path.endswith(".git"):
        path = path[: -len(".git")]
    return path


def resolve_project_item_content(content_node_id: str) -> Optional[Dict]:
    """Resolve a GitHub Projects V2 content_node_id to issue/PR details via GraphQL.

    Returns dict with 'number', 'body', and 'content_type' keys, or None on failure.
    """
    query = """
    query($nodeId: ID!) {
      node(id: $nodeId) {
        ... on Issue {
          number
          body
        }
        ... on PullRequest {
          number
          body
        }
        ... on DraftIssue {
          title
          body
        }
      }
    }
    """
    cmd = [
        "gh", "api", "graphql",
        "-f", f"query={query}",
        "-f", f"nodeId={content_node_id}",
    ]

    env = get_github_env()

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, env=env)
        if result.returncode != 0:
            print(f"GraphQL query failed: {result.stderr}", file=sys.stderr)
            return None

        data = json.loads(result.stdout)
        node = data.get("data", {}).get("node", {})
        if not node:
            return None

        return {
            "number": node.get("number"),
            "body": node.get("body", ""),
            "title": node.get("title", ""),
        }
    except Exception as e:
        print(f"Error resolving content node: {e}", file=sys.stderr)
        return None


def fetch_issue(issue_number: str, repo_path: str) -> GitHubIssue:
    """Fetch GitHub issue using gh CLI and return typed model."""
    # Use JSON output for structured data
    cmd = [
        "gh",
        "issue",
        "view",
        issue_number,
        "-R",
        repo_path,
        "--json",
        "number,title,body,state,author,assignees,labels,milestone,comments,createdAt,updatedAt,closedAt,url",
    ]

    # Set up environment with GitHub token if available
    env = get_github_env()

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, env=env)

        if result.returncode == 0:
            # Parse JSON response into Pydantic model
            issue_data = json.loads(result.stdout)
            issue = GitHubIssue(**issue_data)

            return issue
        else:
            print(result.stderr, file=sys.stderr)
            sys.exit(result.returncode)
    except FileNotFoundError:
        print("Error: GitHub CLI (gh) is not installed.", file=sys.stderr)
        print("\nTo install gh:", file=sys.stderr)
        print("  - macOS: brew install gh", file=sys.stderr)
        print(
            "  - Linux: See https://github.com/cli/cli#installation",
            file=sys.stderr,
        )
        print(
            "  - Windows: See https://github.com/cli/cli#installation", file=sys.stderr
        )
        print("\nAfter installation, authenticate with: gh auth login", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Error parsing issue data: {e}", file=sys.stderr)
        sys.exit(1)


def make_issue_comment(
    issue_id: str,
    comment: str,
    max_retries: int = 3,
    raise_on_failure: bool = False,
) -> bool:
    """Post a comment to a GitHub issue using gh CLI with retry logic.

    Issue comments are progress/status updates — they are never used for
    control flow (workflows branch on subprocess exit codes, not comments).
    A transient GitHub/network blip while posting one must therefore never
    abort a workflow, so this defaults to best-effort: it logs and returns
    False on failure rather than raising. Pass raise_on_failure=True only
    when a missing comment should genuinely be treated as a hard error.

    Args:
        issue_id: The issue number to comment on
        comment: The comment text
        max_retries: Maximum number of retry attempts for transient errors
        raise_on_failure: If True, raise on failure. If False (default), log
            the error and return False instead.

    Returns:
        True if the comment was posted, False if it failed and
        raise_on_failure is False.
    """
    import time

    # Get repo information from git remote
    github_repo_url = get_repo_url()
    repo_path = extract_repo_path(github_repo_url)

    # Ensure comment has ADW_BOT_IDENTIFIER to prevent webhook loops
    if not comment.startswith(ADW_BOT_IDENTIFIER):
        comment = f"{ADW_BOT_IDENTIFIER} {comment}"

    # Build command
    cmd = [
        "gh",
        "issue",
        "comment",
        issue_id,
        "-R",
        repo_path,
        "--body",
        comment,
    ]

    # Set up environment with GitHub token if available
    env = get_github_env()

    # Transient error patterns that warrant a retry.
    # NOTE: these are matched against stderr.lower(), so keep them lowercase.
    transient_errors = [
        "unexpected eof",
        "connection reset",
        "connection refused",
        "timeout",
        "timed out",
        "etimedout",
        "econnreset",
        "econnrefused",
        "socket hang up",
        "network error",
        "error connecting to",
        "could not resolve host",
        "no such host",
        "dial tcp",
        "i/o timeout",
        "tls handshake",
        "temporary failure in name resolution",
        "server error",
        "503",
        "502",
        "504",
    ]

    last_error = None
    for attempt in range(max_retries):
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, env=env)

            if result.returncode == 0:
                print(f"Successfully posted comment to issue #{issue_id}")
                return True
            else:
                error_msg = result.stderr.lower()
                # Check if this is a transient error worth retrying
                is_transient = any(err in error_msg for err in transient_errors)

                if is_transient and attempt < max_retries - 1:
                    wait_time = 2 ** attempt  # Exponential backoff: 1, 2, 4 seconds
                    print(f"Transient error, retrying in {wait_time}s (attempt {attempt + 1}/{max_retries})...")
                    time.sleep(wait_time)
                    last_error = result.stderr
                    continue
                else:
                    print(f"Error posting comment: {result.stderr}", file=sys.stderr)
                    if raise_on_failure:
                        raise RuntimeError(f"Failed to post comment: {result.stderr}")
                    return False
        except RuntimeError:
            raise
        except Exception as e:
            error_str = str(e).lower()
            is_transient = any(err in error_str for err in transient_errors)

            if is_transient and attempt < max_retries - 1:
                wait_time = 2 ** attempt
                print(f"Transient error, retrying in {wait_time}s (attempt {attempt + 1}/{max_retries})...")
                time.sleep(wait_time)
                last_error = e
                continue
            else:
                print(f"Error posting comment: {e}", file=sys.stderr)
                if raise_on_failure:
                    raise
                return False

    # If we exhausted all retries
    print(
        f"Failed to post comment after {max_retries} attempts: {last_error}",
        file=sys.stderr,
    )
    if raise_on_failure:
        raise RuntimeError(
            f"Failed to post comment after {max_retries} attempts: {last_error}"
        )
    return False


def mark_issue_in_progress(issue_id: str) -> None:
    """Mark issue as in progress by adding label and comment."""
    # Get repo information from git remote
    github_repo_url = get_repo_url()
    repo_path = extract_repo_path(github_repo_url)

    # Add "in_progress" label
    cmd = [
        "gh",
        "issue",
        "edit",
        issue_id,
        "-R",
        repo_path,
        "--add-label",
        "in_progress",
    ]

    # Set up environment with GitHub token if available
    env = get_github_env()

    # Try to add label (may fail if label doesn't exist)
    result = subprocess.run(cmd, capture_output=True, text=True, env=env)
    if result.returncode != 0:
        print(f"Note: Could not add 'in_progress' label: {result.stderr}")

    # Post comment indicating work has started
    # make_issue_comment(issue_id, "🚧 ADW is working on this issue...")

    # Assign to self (optional)
    cmd = [
        "gh",
        "issue",
        "edit",
        issue_id,
        "-R",
        repo_path,
        "--add-assignee",
        "@me",
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, env=env)
    if result.returncode == 0:
        print(f"Assigned issue #{issue_id} to self")


def fetch_open_issues(repo_path: str) -> List[GitHubIssueListItem]:
    """Fetch all open issues from the GitHub repository."""
    try:
        cmd = [
            "gh",
            "issue",
            "list",
            "--repo",
            repo_path,
            "--state",
            "open",
            "--json",
            "number,title,body,labels,createdAt,updatedAt",
            "--limit",
            "1000",
        ]

        # Set up environment with GitHub token if available
        env = get_github_env()

        # DEBUG level - not printing command
        result = subprocess.run(
            cmd, capture_output=True, text=True, check=True, env=env
        )

        issues_data = json.loads(result.stdout)
        issues = [GitHubIssueListItem(**issue_data) for issue_data in issues_data]
        print(f"Fetched {len(issues)} open issues")
        return issues

    except subprocess.CalledProcessError as e:
        print(f"ERROR: Failed to fetch issues: {e.stderr}", file=sys.stderr)
        return []
    except json.JSONDecodeError as e:
        print(f"ERROR: Failed to parse issues JSON: {e}", file=sys.stderr)
        return []


def fetch_issue_comments(repo_path: str, issue_number: int) -> List[Dict]:
    """Fetch all comments for a specific issue."""
    try:
        cmd = [
            "gh",
            "issue",
            "view",
            str(issue_number),
            "--repo",
            repo_path,
            "--json",
            "comments",
        ]

        # Set up environment with GitHub token if available
        env = get_github_env()

        result = subprocess.run(
            cmd, capture_output=True, text=True, check=True, env=env
        )
        data = json.loads(result.stdout)
        comments = data.get("comments", [])

        # Sort comments by creation time
        comments.sort(key=lambda c: c.get("createdAt", ""))

        # DEBUG level - not printing
        return comments

    except subprocess.CalledProcessError as e:
        print(
            f"ERROR: Failed to fetch comments for issue #{issue_number}: {e.stderr}",
            file=sys.stderr,
        )
        return []
    except json.JSONDecodeError as e:
        print(
            f"ERROR: Failed to parse comments JSON for issue #{issue_number}: {e}",
            file=sys.stderr,
        )
        return []


def find_keyword_from_comment(keyword: str, issue: GitHubIssue) -> Optional[GitHubComment]:
    """Find the latest comment containing a specific keyword.
    
    Args:
        keyword: The keyword to search for in comments
        issue: The GitHub issue containing comments
        
    Returns:
        The latest GitHubComment containing the keyword, or None if not found
    """
    # Sort comments by created_at date (newest first)
    sorted_comments = sorted(issue.comments, key=lambda c: c.created_at, reverse=True)
    
    # Search through sorted comments (newest first)
    for comment in sorted_comments:
        # Skip ADW bot comments to prevent loops
        if ADW_BOT_IDENTIFIER in comment.body:
            continue
            
        if keyword in comment.body:
            return comment
    
    return None


def fetch_project_items(owner: str, project_number: int) -> List[Dict]:
    """Fetch all items from a GitHub Projects V2 board via paginated GraphQL.

    Each returned dict has: 'id', 'createdAt', 'type', 'status' (the Status
    field's single-select name, or None), 'title', and 'number' (issue/PR
    number, or None for draft issues).

    Tries the owner as an organization first, then falls back to a user
    account, so it works for both namespaces. Returns an empty list (with an
    ERROR printed to stderr) on any failure — never raises.
    """
    query_template = """
    query($owner: String!, $number: Int!, $cursor: String) {
      %s(login: $owner) {
        projectV2(number: $number) {
          items(first: 100, after: $cursor) {
            pageInfo { hasNextPage endCursor }
            nodes {
              id
              createdAt
              type
              fieldValueByName(name: "Status") {
                ... on ProjectV2ItemFieldSingleSelectValue { name }
              }
              content {
                ... on Issue { number title }
                ... on DraftIssue { title }
                ... on PullRequest { number title }
              }
            }
          }
        }
      }
    }
    """

    env = get_github_env()

    for owner_type in ["organization", "user"]:
        query = query_template % owner_type
        items: List[Dict] = []
        cursor: Optional[str] = None
        failed = False

        while True:
            cmd = [
                "gh", "api", "graphql",
                "-f", f"query={query}",
                "-f", f"owner={owner}",
                "-F", f"number={project_number}",
            ]
            if cursor:
                cmd += ["-f", f"cursor={cursor}"]

            try:
                result = subprocess.run(cmd, capture_output=True, text=True, env=env)
                if result.returncode != 0:
                    print(
                        f"Project items query failed ({owner_type}): {result.stderr}",
                        file=sys.stderr,
                    )
                    failed = True
                    break

                data = json.loads(result.stdout)
                project = (data.get("data", {}).get(owner_type) or {}).get("projectV2")
                if not project:
                    failed = True
                    break

                page = project.get("items", {})
                for node in page.get("nodes", []):
                    content = node.get("content") or {}
                    status_value = node.get("fieldValueByName") or {}
                    items.append({
                        "id": node.get("id"),
                        "createdAt": node.get("createdAt"),
                        "type": node.get("type"),
                        "status": status_value.get("name"),
                        "title": content.get("title", ""),
                        "number": content.get("number"),
                    })

                page_info = page.get("pageInfo", {})
                if not page_info.get("hasNextPage"):
                    return items
                cursor = page_info.get("endCursor")
            except Exception as e:
                print(f"Error fetching project items: {e}", file=sys.stderr)
                failed = True
                break

        if not failed:
            return items

    print(
        f"Could not fetch project {project_number} for '{owner}' as organization or user",
        file=sys.stderr,
    )
    return []


def delete_project_item(owner: str, project_number: int, item_id: str) -> bool:
    """Delete a single item from a GitHub Projects V2 board.

    For issue/PR-backed cards this removes the card only; for draft issues it
    deletes the draft entirely. Returns True on success.
    """
    cmd = [
        "gh", "project", "item-delete", str(project_number),
        "--owner", owner,
        "--id", item_id,
    ]

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, env=get_github_env())
        if result.returncode != 0:
            print(f"Failed to delete project item {item_id}: {result.stderr}", file=sys.stderr)
            return False
        return True
    except Exception as e:
        print(f"Error deleting project item {item_id}: {e}", file=sys.stderr)
        return False
