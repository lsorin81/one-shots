#!/usr/bin/env python3
"""Test model selection functionality for ADW workflows."""

import sys
import os

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from adw_modules.agent import (
    get_model_for_slash_command,
    SLASH_COMMAND_MODEL_MAP,
)
from adw_modules.data_types import AgentTemplateRequest

VALID_MODELS = {"sonnet", "opus", "fable"}


def test_model_mapping_structure():
    """Test that every command maps to a single valid model."""
    print("Testing model mapping structure...")

    invalid = []
    for command, model in SLASH_COMMAND_MODEL_MAP.items():
        if model not in VALID_MODELS:
            invalid.append(f"{command} → {model}")

    if invalid:
        print(f"❌ Commands with invalid model: {invalid}")
    else:
        print(f"✅ All {len(SLASH_COMMAND_MODEL_MAP)} commands map to a valid model")

    return len(invalid) == 0


def test_model_mapping_lookups():
    """Test model mapping lookups directly from SLASH_COMMAND_MODEL_MAP."""
    print("\nTesting model mapping lookups...")

    test_cases = [
        # (command, expected)
        ("/implement", "sonnet"),
        ("/classify_issue", "sonnet"),
        ("/review", "fable"),
    ]

    all_passed = True
    for command, expected in test_cases:
        result = SLASH_COMMAND_MODEL_MAP.get(command, "unknown")
        if result == expected:
            print(f"✅ {command} → {result}")
        else:
            print(f"❌ {command} → {result} (expected {expected})")
            all_passed = False

    return all_passed


def test_get_model_for_slash_command():
    """Test the get_model_for_slash_command function."""
    print("\nTesting get_model_for_slash_command...")

    all_passed = True

    request = AgentTemplateRequest(
        agent_name="test",
        slash_command="/implement",
        args=["plan.md"],
        adw_id="test1234",
    )

    model = get_model_for_slash_command(request)
    expected = SLASH_COMMAND_MODEL_MAP["/implement"]
    if model == expected:
        print(f"✅ /implement → {model}")
    else:
        print(f"❌ /implement → {model} (expected {expected})")
        all_passed = False

    # Unmapped commands fall back to the default (model_construct skips
    # validation since every valid SlashCommand is mapped)
    request_unmapped = AgentTemplateRequest.model_construct(
        agent_name="test",
        slash_command="/not_a_real_command",
        args=[],
        adw_id="test1234",
    )

    model = get_model_for_slash_command(request_unmapped, default="sonnet")
    if model == "sonnet":
        print(f"✅ Unmapped command → {model} (default)")
    else:
        print(f"❌ Unmapped command → {model} (expected sonnet)")
        all_passed = False

    return all_passed


def main():
    """Run all tests."""
    print("ADW Model Selection Tests")
    print("=" * 50)

    all_tests_passed = True

    if not test_model_mapping_structure():
        all_tests_passed = False

    if not test_model_mapping_lookups():
        all_tests_passed = False

    if not test_get_model_for_slash_command():
        all_tests_passed = False

    print("\n" + "=" * 50)
    if all_tests_passed:
        print("✅ All tests passed!")
        return 0
    else:
        print("❌ Some tests failed!")
        return 1


if __name__ == "__main__":
    sys.exit(main())
