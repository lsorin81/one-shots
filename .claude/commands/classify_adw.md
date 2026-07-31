# ADW Workflow Extraction

Extract ADW workflow information from the text below and return a JSON response.

## Instructions

- Look for ADW workflow commands in the text (e.g., `/adw_plan_iso`, `/adw_build_iso`, `/adw_test_iso`, `/adw_review_iso`, `/adw_document_iso`, `/adw_patch_iso`, `/adw_patch_ZTE_iso`, `/adw_plan_build_iso`, `/adw_plan_build_test_iso`, `/adw_plan_build_test_review_iso`, `/adw_sdlc_iso`, `/adw_sdlc_ZTE_iso`, `/adw_one_shot`)
- Also recognize commands without the `_iso` suffix and automatically add it (e.g., `/adw_plan` → `/adw_plan_iso`)
- Also recognize variations like `adw_plan_build`, `adw plan build`, `/adw plan then build`, etc. and map to the correct command
- Look for ADW IDs (8-character alphanumeric strings, often after "adw_id:" or "ADW ID:" or similar)
- Return a JSON object with the extracted information
- If no ADW workflow is found, return empty JSON: `{}`
- IMPORTANT: DO NOT RUN the `adw_sdlc_ZTE_iso` or `adw_patch_ZTE_iso` workflows unless `ZTE` is EXPLICITLY uppercased. These are dangerous workflows and it needs to be absolutely clear when we're running them. If zte is not capitalized, then run the non-zte version instead (`/adw_sdlc_iso` for sdlc, `/adw_patch_iso` for patch).
- IMPORTANT: The inverse also holds — if the text EXPLICITLY contains a ZTE command with `ZTE` uppercased (e.g. `/adw_patch_ZTE_iso` or `/adw_sdlc_ZTE_iso`), you MUST return that ZTE command. Never downgrade an explicit uppercase-ZTE request to the non-ZTE version (e.g. do not return `/adw_patch_iso` when the text says `/adw_patch_ZTE_iso`).

## Valid ADW Commands

- `/adw_plan_iso` - Planning only
- `/adw_build_iso` - Building only (requires adw_id)
- `/adw_test_iso` - Testing only (requires adw_id)
- `/adw_review_iso` - Review only (requires adw_id)
- `/adw_document_iso` - Documentation only (requires adw_id)
- `/adw_ship_iso` - Ship/approve and merge PR (requires adw_id)
- `/adw_patch_iso` - Direct patch from issue
- `/adw_patch_ZTE_iso` - Patch Zero Touch Execution: Direct patch from issue + auto-merge to production. Note: 'ZTE' must be capitalized. Do not run this if 'zte' is not capitalized.
- `/adw_plan_build_iso` - Plan + Build
- `/adw_plan_build_test_iso` - Plan + Build + Test
- `/adw_plan_build_review_iso` - Plan + Build + Review (skips test)
- `/adw_plan_build_document_iso` - Plan + Build + Document (skips test and review)
- `/adw_plan_build_test_review_iso` - Plan + Build + Test + Review
- `/adw_sdlc_iso` - Complete SDLC: Plan + Build + Test + Review + Document
- `/adw_sdlc_ZTE_iso` - Zero Touch Execution: Complete SDLC + auto-merge to production. Note: as per instructions, 'ZTE' must be capitalized. Do not run this if 'zte' is not capitalized.
- `/adw_one_shot` - Bootstrap and customize an app in the one-shots monorepo

## Response Format

Respond ONLY with a JSON object in this format:
```json
{
  "adw_slash_command": "/adw_plan",
  "adw_id": "abc12345"
}
```

Fields:
- `adw_slash_command`: The ADW command found (include the slash)
- `adw_id`: The 8-character ADW ID if found

If only some fields are found, include only those fields.
If nothing is found, return: `{}`

## Text to Analyze

$ARGUMENTS
