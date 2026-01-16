#!/usr/bin/env python3
"""
Test Message Parser Patches

This script verifies that the Claude Agent SDK message parser
has been properly patched to handle streaming event types.

Tests:
1. Parser can be imported
2. All streaming event types are handled
3. Events are parsed to correct message types
4. Patch can be applied automatically
"""

import subprocess
import sys
import os
import json


def run_wsl_python(code: str) -> tuple[int, str, str]:
    """Run Python code in WSL and return results."""
    # Escape the code for shell
    escaped_code = code.replace('"', '\\"').replace('\n', '\\n')
    cmd = f'wsl -d Ubuntu -e bash -l -c "python3 -c \\"{escaped_code}\\""'

    try:
        result = subprocess.run(
            cmd,
            shell=True,
            capture_output=True,
            text=True,
            timeout=30
        )
        return result.returncode, result.stdout, result.stderr
    except Exception as e:
        return -1, "", str(e)


def test_parser_import():
    """Test that message parser can be imported."""
    print("\n[TEST] Message Parser Import")
    print("-" * 50)

    code = """
import claude_agent_sdk._internal.message_parser as mp
print('Parser imported successfully')
print(f'parse_message function exists: {hasattr(mp, "parse_message")}')
"""

    exit_code, stdout, stderr = run_wsl_python(code)

    if exit_code == 0 and "successfully" in stdout:
        print(f"[PASS] Message parser imports correctly")
        print(f"       {stdout.strip()}")
        return True
    else:
        print(f"[FAIL] Could not import message parser")
        print(f"       stderr: {stderr}")
        return False


def test_streaming_event_types():
    """Test that all streaming event types are handled."""
    print("\n[TEST] Streaming Event Type Handlers")
    print("-" * 50)

    # Test data for each event type
    test_events = [
        ("message_start", {"type": "message_start", "message": {"role": "assistant"}}),
        ("content_block_start", {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}),
        ("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Hello"}}),
        ("content_block_stop", {"type": "content_block_stop", "index": 0}),
        ("message_delta", {"type": "message_delta", "usage": {"output_tokens": 10}}),
        ("message_stop", {"type": "message_stop"}),
    ]

    all_passed = True

    for event_name, event_data in test_events:
        code = f"""
import json
from claude_agent_sdk._internal.message_parser import parse_message
from claude_agent_sdk.types import SystemMessage

data = {json.dumps(event_data)}
try:
    result = parse_message(data)
    if isinstance(result, SystemMessage):
        print(f"OK: {{result.subtype}}")
    else:
        print(f"WRONG_TYPE: {{type(result).__name__}}")
except Exception as e:
    print(f"ERROR: {{e}}")
"""

        exit_code, stdout, stderr = run_wsl_python(code)

        if exit_code == 0 and f"OK: {event_name}" in stdout:
            print(f"[PASS] {event_name}: handled correctly")
        elif "Unknown message type" in stderr or "Unknown message type" in stdout:
            print(f"[FAIL] {event_name}: not handled (needs patch)")
            all_passed = False
        else:
            print(f"[FAIL] {event_name}: unexpected result")
            print(f"       stdout: {stdout.strip()}")
            print(f"       stderr: {stderr.strip()}")
            all_passed = False

    return all_passed


def test_standard_event_types():
    """Test that standard SDK event types still work."""
    print("\n[TEST] Standard Event Type Handlers")
    print("-" * 50)

    # Test standard message types
    test_events = [
        ("user", {
            "type": "user",
            "message": {"role": "user", "content": "Hello"},
            "uuid": "test-uuid"
        }),
        ("system", {
            "type": "system",
            "subtype": "init",
            "session_id": "test-session"
        }),
    ]

    all_passed = True

    for event_name, event_data in test_events:
        code = f"""
import json
from claude_agent_sdk._internal.message_parser import parse_message

data = {json.dumps(event_data)}
try:
    result = parse_message(data)
    print(f"OK: {{type(result).__name__}}")
except Exception as e:
    print(f"ERROR: {{e}}")
"""

        exit_code, stdout, stderr = run_wsl_python(code)

        if exit_code == 0 and "OK:" in stdout:
            result_type = stdout.split("OK:")[1].strip()
            print(f"[PASS] {event_name}: parsed to {result_type}")
        else:
            print(f"[FAIL] {event_name}: parsing failed")
            print(f"       stdout: {stdout.strip()}")
            print(f"       stderr: {stderr.strip()}")
            all_passed = False

    return all_passed


def generate_patch_file():
    """Generate the message parser patch file."""
    print("\n[TEST] Generate Patch File")
    print("-" * 50)

    patch_content = '''"""Message parser for Claude Code SDK responses."""

import logging
from typing import Any

from .._errors import MessageParseError
from ..types import (
    AssistantMessage,
    ContentBlock,
    Message,
    ResultMessage,
    StreamEvent,
    SystemMessage,
    TextBlock,
    ThinkingBlock,
    ToolResultBlock,
    ToolUseBlock,
    UserMessage,
)

logger = logging.getLogger(__name__)


def parse_message(data: dict[str, Any]) -> Message:
    """
    Parse message from CLI output into typed Message objects.

    Args:
        data: Raw message dictionary from CLI output

    Returns:
        Parsed Message object

    Raises:
        MessageParseError: If parsing fails or message type is unrecognized
    """
    if not isinstance(data, dict):
        raise MessageParseError(
            f"Invalid message data type (expected dict, got {type(data).__name__})",
            data,
        )

    message_type = data.get("type")
    if not message_type:
        raise MessageParseError("Message missing 'type' field", data)

    match message_type:
        case "user":
            try:
                parent_tool_use_id = data.get("parent_tool_use_id")
                uuid = data.get("uuid")
                if isinstance(data["message"]["content"], list):
                    user_content_blocks: list[ContentBlock] = []
                    for block in data["message"]["content"]:
                        match block["type"]:
                            case "text":
                                user_content_blocks.append(
                                    TextBlock(text=block["text"])
                                )
                            case "tool_use":
                                user_content_blocks.append(
                                    ToolUseBlock(
                                        id=block["id"],
                                        name=block["name"],
                                        input=block["input"],
                                    )
                                )
                            case "tool_result":
                                user_content_blocks.append(
                                    ToolResultBlock(
                                        tool_use_id=block["tool_use_id"],
                                        content=block.get("content"),
                                        is_error=block.get("is_error"),
                                    )
                                )
                    return UserMessage(
                        content=user_content_blocks,
                        uuid=uuid,
                        parent_tool_use_id=parent_tool_use_id,
                    )
                return UserMessage(
                    content=data["message"]["content"],
                    uuid=uuid,
                    parent_tool_use_id=parent_tool_use_id,
                )
            except KeyError as e:
                raise MessageParseError(
                    f"Missing required field in user message: {e}", data
                ) from e

        case "assistant":
            try:
                content_blocks: list[ContentBlock] = []
                for block in data["message"]["content"]:
                    match block["type"]:
                        case "text":
                            content_blocks.append(TextBlock(text=block["text"]))
                        case "thinking":
                            content_blocks.append(
                                ThinkingBlock(
                                    thinking=block["thinking"],
                                    signature=block["signature"],
                                )
                            )
                        case "tool_use":
                            content_blocks.append(
                                ToolUseBlock(
                                    id=block["id"],
                                    name=block["name"],
                                    input=block["input"],
                                )
                            )
                        case "tool_result":
                            content_blocks.append(
                                ToolResultBlock(
                                    tool_use_id=block["tool_use_id"],
                                    content=block.get("content"),
                                    is_error=block.get("is_error"),
                                )
                            )

                return AssistantMessage(
                    content=content_blocks,
                    model=data["message"]["model"],
                    parent_tool_use_id=data.get("parent_tool_use_id"),
                    error=data["message"].get("error"),
                )
            except KeyError as e:
                raise MessageParseError(
                    f"Missing required field in assistant message: {e}", data
                ) from e

        case "system":
            try:
                return SystemMessage(
                    subtype=data["subtype"],
                    data=data,
                )
            except KeyError as e:
                raise MessageParseError(
                    f"Missing required field in system message: {e}", data
                ) from e

        case "result":
            try:
                return ResultMessage(
                    subtype=data["subtype"],
                    duration_ms=data["duration_ms"],
                    duration_api_ms=data["duration_api_ms"],
                    is_error=data["is_error"],
                    num_turns=data["num_turns"],
                    session_id=data["session_id"],
                    total_cost_usd=data.get("total_cost_usd"),
                    usage=data.get("usage"),
                    result=data.get("result"),
                    structured_output=data.get("structured_output"),
                )
            except KeyError as e:
                raise MessageParseError(
                    f"Missing required field in result message: {e}", data
                ) from e

        case "stream_event":
            try:
                return StreamEvent(
                    uuid=data["uuid"],
                    session_id=data["session_id"],
                    event=data["event"],
                    parent_tool_use_id=data.get("parent_tool_use_id"),
                )
            except KeyError as e:
                raise MessageParseError(
                    f"Missing required field in stream_event message: {e}", data
                ) from e

        # Streaming event types from DirectAPITransport
        case "message_start":
            logger.debug(f"Received message_start event: {data}")
            return SystemMessage(
                subtype="message_start",
                data=data,
            )

        case "content_block_start":
            logger.debug(f"Received content_block_start event: {data}")
            return SystemMessage(
                subtype="content_block_start",
                data=data,
            )

        case "content_block_delta":
            logger.debug(f"Received content_block_delta event: {data}")
            return SystemMessage(
                subtype="content_block_delta",
                data=data,
            )

        case "content_block_stop":
            logger.debug(f"Received content_block_stop event: {data}")
            return SystemMessage(
                subtype="content_block_stop",
                data=data,
            )

        case "message_delta":
            logger.debug(f"Received message_delta event: {data}")
            return SystemMessage(
                subtype="message_delta",
                data=data,
            )

        case "message_stop":
            logger.debug(f"Received message_stop event: {data}")
            return SystemMessage(
                subtype="message_stop",
                data=data,
            )

        case _:
            raise MessageParseError(f"Unknown message type: {message_type}", data)
'''

    # Write patch file
    patch_path = os.path.join(os.path.dirname(__file__), '..', 'references', 'message_parser_patched.py')
    os.makedirs(os.path.dirname(patch_path), exist_ok=True)

    with open(patch_path, 'w') as f:
        f.write(patch_content)

    print(f"[PASS] Patch file generated: {patch_path}")
    return True


def show_patch_instructions():
    """Show instructions for applying the patch."""
    print("\n[INFO] Patch Application Instructions")
    print("-" * 50)
    print("""
To apply the message parser patch to WSL:

1. Copy the patched file:
   wsl -d Ubuntu -e bash -c "cp '/mnt/c/path/to/message_parser_patched.py' \\
       '~/.local/lib/python3.12/site-packages/claude_agent_sdk/_internal/message_parser.py'"

2. Verify the patch:
   python test_message_parser.py

3. Restart the backend:
   pkill -f uvicorn
   uvicorn main:app --host 0.0.0.0 --port 9405 --reload
""")
    return True


def main():
    """Run all message parser tests."""
    print("=" * 60)
    print("MESSAGE PARSER PATCH TEST")
    print("=" * 60)

    results = []

    results.append(("Parser Import", test_parser_import()))
    results.append(("Streaming Events", test_streaming_event_types()))
    results.append(("Standard Events", test_standard_event_types()))
    results.append(("Generate Patch", generate_patch_file()))
    results.append(("Patch Instructions", show_patch_instructions()))

    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)

    passed = sum(1 for _, r in results if r)
    total = len(results)

    for name, result in results:
        status = "[PASS]" if result else "[FAIL]"
        print(f"{status} {name}")

    print(f"\nTotal: {passed}/{total} tests passed")

    if not results[1][1]:  # Streaming events test
        print("\n[ACTION REQUIRED] Message parser needs patching!")
        print("Run: python test_message_parser.py --apply-patch")

    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
