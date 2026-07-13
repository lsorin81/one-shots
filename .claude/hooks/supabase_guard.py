#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.8"
# ///

"""PreToolUse guard: block destructive SQL sent through the Supabase MCP server.

The Supabase MCP exposes execute_sql / apply_migration, either of which can run
arbitrary DDL/DML. This is a defense-in-depth tripwire that denies statements which
drop databases, drop or truncate tables, or delete rows. It is regex-based and
deliberately conservative -- a backstop, NOT a substitute for least-privilege
database roles.
"""

import json
import re
import sys

# Destructive statement patterns. DELETE/DROP are matched only in their statement
# form (DELETE FROM, DROP <object>) to avoid tripping on identifiers like
# deleted_at or a column literally named "drop".
DESTRUCTIVE_PATTERNS = [
    r'\bdrop\s+(table|database|schema|view|index|function|trigger|type|sequence|role|user|policy|extension|column|materialized\s+view)\b',
    r'\btruncate\b',
    r'\bdelete\s+from\b',
]


def extract_sql(tool_input):
    # Both execute_sql and apply_migration carry the statement in `query`.
    return tool_input.get('query') or tool_input.get('sql') or ''


def is_destructive_sql(sql):
    # Strip comments so a commented-out keyword doesn't trip the guard.
    sql = re.sub(r'--[^\n]*', ' ', sql)
    sql = re.sub(r'/\*.*?\*/', ' ', sql, flags=re.DOTALL)
    return any(re.search(p, sql, re.IGNORECASE) for p in DESTRUCTIVE_PATTERNS)


def main():
    try:
        input_data = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        sys.exit(0)

    tool_name = input_data.get('tool_name', '')
    tool_input = input_data.get('tool_input', {}) or {}

    # Only inspect Supabase MCP tool calls (e.g. mcp__supabase__execute_sql).
    if 'supabase' not in tool_name:
        sys.exit(0)

    sql = extract_sql(tool_input)
    if sql and is_destructive_sql(sql):
        print(
            "BLOCKED: Destructive SQL (DROP / TRUNCATE / DELETE) via the Supabase "
            "MCP is prohibited by policy.",
            file=sys.stderr,
        )
        print(
            "Remove the destructive statement, or perform it manually with a "
            "privileged role outside the agent.",
            file=sys.stderr,
        )
        sys.exit(2)  # Exit code 2 blocks the tool call and shows stderr to Claude

    sys.exit(0)


if __name__ == '__main__':
    main()
