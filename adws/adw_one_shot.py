#!/usr/bin/env -S uv run
# /// script
# dependencies = ["python-dotenv", "pydantic", "boto3"]
# ///

"""Bootstrap, customize, publish, and preview a one-shot Next.js app."""

import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import time
from typing import Optional
from urllib.error import URLError
from urllib.request import urlopen

from dotenv import load_dotenv

from adw_modules.agent import execute_template
from adw_modules.data_types import AgentTemplateRequest, GitHubIssue
from adw_modules.github import (
    extract_repo_path,
    fetch_issue,
    get_repo_url,
    make_issue_comment,
)
from adw_modules.r2_uploader import R2Uploader
from adw_modules.state import ADWState
from adw_modules.utils import check_env_vars, get_safe_subprocess_env, setup_logger
from adw_modules.workflow_ops import ensure_adw_id, format_issue_message
from adw_modules.worktree_ops import (
    find_next_available_ports,
    get_ports_for_adw,
    is_port_available,
)

WORKFLOW = "adw_one_shot"
PUBLIC_REPO = "lsorin81/one-shots"


def env_flag(name: str, default: bool = True) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() not in {"0", "false", "no", "off"}


def truncate_error(error: object, limit: int = 1200) -> str:
    text = str(error).strip() or error.__class__.__name__
    return text if len(text) <= limit else text[:limit] + "…"


def run_checked(
    command: list[str],
    *,
    cwd: Path,
    timeout: Optional[int] = None,
    env: Optional[dict[str, str]] = None,
) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        command,
        cwd=cwd,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "command failed").strip()
        raise RuntimeError(f"{' '.join(command)}: {detail}")
    return result


def slugify(title: str, adw_id: str, apps_dir: Path) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60].rstrip("-")
    base = base or f"app-{adw_id}"
    candidates = [base, *(f"{base}-{n}" for n in range(2, 10)), f"{base}-{adw_id}"]
    for candidate in candidates:
        if not (apps_dir / candidate).exists():
            return candidate
    raise RuntimeError(f"Could not allocate an app slug for {base}")


def git_commit_and_push(repo_root: Path, paths: list[str], message: str) -> None:
    run_checked(["git", "add", "--", *paths], cwd=repo_root)
    run_checked(["git", "commit", "-m", message], cwd=repo_root)
    run_checked(["git", "push"], cwd=repo_root)


def wait_for_server(process: subprocess.Popen, url: str, timeout: int = 180) -> None:
    deadline = time.monotonic() + timeout
    last_error = "server did not respond"
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"dev server exited with status {process.returncode}")
        try:
            with urlopen(url, timeout=5) as response:
                if response.status < 500:
                    return
        except (URLError, OSError) as error:
            last_error = str(error)
        time.sleep(2)
    raise TimeoutError(f"Timed out waiting for {url}: {last_error}")


def take_screenshot(repo_root: Path, url: str, output: Path, logger) -> bool:
    command = [
        "npx",
        "--yes",
        "playwright",
        "screenshot",
        "--viewport-size",
        "1280,800",
        "--wait-for-timeout",
        "7000",
        url,
        str(output),
    ]
    try:
        run_checked(command, cwd=repo_root, timeout=120, env=get_safe_subprocess_env())
        return output.exists()
    except Exception as first_error:
        message = str(first_error).lower()
        missing_browser = any(
            marker in message
            for marker in (
                "executable doesn't exist",
                "browser executable",
                "install chromium",
            )
        )
        if not missing_browser:
            logger.warning("Screenshot failed: %s", truncate_error(first_error))
            return False
        try:
            run_checked(
                ["npx", "--yes", "playwright", "install", "chromium"],
                cwd=repo_root,
                timeout=300,
                env=get_safe_subprocess_env(),
            )
            run_checked(
                command, cwd=repo_root, timeout=120, env=get_safe_subprocess_env()
            )
            return output.exists()
        except Exception as retry_error:
            logger.warning("Screenshot retry failed: %s", truncate_error(retry_error))
            return False


def stop_process_group(process: Optional[subprocess.Popen], logger) -> None:
    if process is None or process.poll() is not None:
        return
    try:
        os.killpg(os.getpgid(process.pid), signal.SIGTERM)
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        logger.warning("Dev server did not stop after SIGTERM; sending SIGKILL")
        os.killpg(os.getpgid(process.pid), signal.SIGKILL)
        process.wait(timeout=5)
    except ProcessLookupError:
        pass


def main() -> None:
    load_dotenv()
    if len(sys.argv) < 2:
        print("Usage: uv run adws/adw_one_shot.py <issue-number> [adw-id]")
        raise SystemExit(1)

    issue_number = sys.argv[1]
    supplied_adw_id = sys.argv[2] if len(sys.argv) > 2 else None
    adw_id = ensure_adw_id(issue_number, supplied_adw_id)
    logger = setup_logger(adw_id, WORKFLOW)
    state = ADWState.load(adw_id, logger) or ADWState(adw_id)
    state.update(adw_id=adw_id, issue_number=issue_number)
    state.append_adw_id(WORKFLOW)
    state.save(WORKFLOW)

    repo_root = Path(__file__).resolve().parent.parent
    apps_dir = repo_root / "apps"
    apps_dir.mkdir(exist_ok=True)
    process: Optional[subprocess.Popen] = None
    current_step = "initialization"

    def comment(message: str) -> None:
        make_issue_comment(issue_number, format_issue_message(adw_id, "ops", message))

    try:
        current_step = "environment validation"
        customize = env_flag("ADW_BOOTSTRAP_CUSTOMIZE", True)
        if customize:
            check_env_vars(logger)

        current_step = "fetch issue"
        repo_path = extract_repo_path(get_repo_url())
        issue: GitHubIssue = fetch_issue(issue_number, repo_path)
        slug = slugify(issue.title, adw_id, apps_dir)
        app_dir = apps_dir / slug
        app_rel = f"apps/{slug}"
        state.update(app_slug=slug, app_path=app_rel)
        state.save(WORKFLOW)
        comment(f"🚀 Starting one-shot app `{slug}`")

        current_step = "scaffold"
        scaffold_env = get_safe_subprocess_env()
        scaffold_env.update({"CI": "1", "NEXT_TELEMETRY_DISABLED": "1"})
        run_checked(
            [
                "npx",
                "--yes",
                "create-next-app@latest",
                app_rel,
                "--typescript",
                "--eslint",
                "--tailwind",
                "--app",
                "--src-dir",
                "--import-alias",
                "@/*",
                "--use-npm",
                "--turbopack",
                "--yes",
            ],
            cwd=repo_root,
            timeout=900,
            env=scaffold_env,
        )
        # Keep a staged vanilla baseline so a failed agent pass can be rolled back
        # without deleting the newly-created, otherwise-untracked scaffold.
        run_checked(["git", "add", "--", app_rel], cwd=repo_root)
        comment(f"✅ Scaffolded `{app_rel}`")

        if customize:
            current_step = "customization"
            issue_json = json.dumps({"title": issue.title, "body": issue.body or ""})
            customization_error: Optional[object] = None
            try:
                response = execute_template(
                    AgentTemplateRequest(
                        agent_name="one_shot_scaffolder",
                        slash_command="/scaffold_app",
                        args=[str(app_dir), issue_json],
                        adw_id=adw_id,
                    )
                )
                if not response.success:
                    customization_error = response.output
            except Exception as error:
                customization_error = error

            if customization_error is not None:
                logger.warning(
                    "Customization failed: %s", truncate_error(customization_error)
                )
                run_checked(["git", "checkout", "--", app_rel], cwd=repo_root)
                run_checked(["git", "clean", "-fd", "--", app_rel], cwd=repo_root)
                comment("⚠️ Customization failed; continuing with the vanilla scaffold.")
            else:
                comment("✅ Customized the app from the issue brief")

        current_step = "commit and push"
        run_checked(["git", "add", "--", app_rel], cwd=repo_root)
        run_checked(
            [
                "git",
                "commit",
                "-m",
                f"Add one-shot app {slug} from issue #{issue_number} (adw {adw_id})",
            ],
            cwd=repo_root,
        )
        run_checked(["git", "push"], cwd=repo_root)
        comment("✅ Committed and pushed the app to `main`")

        current_step = "dev server verification"
        port = get_ports_for_adw(adw_id)
        if not is_port_available(port):
            port = find_next_available_ports(adw_id)
        state.update(dev_server_port=port)
        state.save(WORKFLOW)
        log_dir = repo_root / "agents" / adw_id / WORKFLOW
        log_dir.mkdir(parents=True, exist_ok=True)
        dev_log = open(log_dir / "dev_server.log", "a", encoding="utf-8")
        try:
            process = subprocess.Popen(
                [
                    "npm",
                    "run",
                    "dev",
                    "--",
                    "--port",
                    str(port),
                    "--hostname",
                    "127.0.0.1",
                ],
                cwd=app_dir,
                env=get_safe_subprocess_env(),
                stdin=subprocess.DEVNULL,
                stdout=dev_log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
                text=True,
            )
            url = f"http://127.0.0.1:{port}/"
            wait_for_server(process, url)
            comment(f"✅ Verified the app at `{url}`")

            current_step = "screenshot"
            screenshot_path = log_dir / f"{slug}.png"
            screenshot_url: Optional[str] = None
            if take_screenshot(repo_root, url, screenshot_path, logger):
                uploader = R2Uploader(logger)
                screenshot_url = uploader.upload_file(
                    str(screenshot_path), f"adw/{adw_id}/one-shot/{slug}.png"
                )
                if not screenshot_url:
                    current_step = "screenshot fallback"
                    docs_dir = app_dir / "docs"
                    docs_dir.mkdir(exist_ok=True)
                    fallback_path = docs_dir / "screenshot.png"
                    shutil.copy2(screenshot_path, fallback_path)
                    git_commit_and_push(
                        repo_root,
                        [f"{app_rel}/docs/screenshot.png"],
                        f"Add screenshot for one-shot app {slug} (adw {adw_id})",
                    )
                    screenshot_url = (
                        f"https://raw.githubusercontent.com/{PUBLIC_REPO}/main/"
                        f"{app_rel}/docs/screenshot.png"
                    )
            else:
                comment("⚠️ App verified, but the screenshot could not be captured.")

            screenshot_line = (
                f"\n\n![{slug}]({screenshot_url})" if screenshot_url else ""
            )
            comment(
                f"🎉 One-shot complete\n\n"
                f"- App: `{app_rel}`\n"
                f"- Verified port: `{port}`\n"
                f"- Run: `cd ~/Desktop/one-shots/{app_rel} && npm run dev`"
                f"{screenshot_line}"
            )
        finally:
            stop_process_group(process, logger)
            dev_log.close()
    except BaseException as error:
        logger.exception("One-shot failed at %s", current_step)
        try:
            comment(f"❌ One-shot failed at {current_step}: {truncate_error(error)}")
        except Exception as comment_error:
            logger.warning("Could not post failure comment: %s", comment_error)
        raise SystemExit(1) from error
    finally:
        stop_process_group(process, logger)


if __name__ == "__main__":
    main()
