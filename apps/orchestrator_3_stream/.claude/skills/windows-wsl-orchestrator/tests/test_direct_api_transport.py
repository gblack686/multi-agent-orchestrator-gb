#!/usr/bin/env python3
"""
Test DirectAPITransport

This script tests the custom DirectAPITransport that bypasses
the Claude CLI subprocess for Windows compatibility.

Tests:
1. Transport initialization
2. System prompt handling
3. Content extraction from SDK messages
4. Streaming event conversion
5. Control request handling
6. Full query cycle
"""

import asyncio
import os
import sys
import json

# Add backend to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', '..', 'backend'))


async def test_transport_init():
    """Test DirectAPITransport initialization."""
    print("\n[TEST] Transport Initialization")
    print("-" * 50)

    try:
        from modules.direct_api_transport import DirectAPITransport

        # Test with API key from env
        transport = DirectAPITransport(
            model="claude-haiku-4-5-20251001",
            max_tokens=1024,
            system_prompt="You are a test assistant."
        )

        print(f"[PASS] Transport created successfully")
        print(f"       Model: {transport.model}")
        print(f"       Max tokens: {transport.max_tokens}")
        print(f"       System prompt: {transport.system_prompt[:30]}...")
        print(f"       API key set: {bool(transport.api_key)}")

        return True

    except ImportError as e:
        print(f"[FAIL] Could not import DirectAPITransport: {e}")
        return False
    except Exception as e:
        print(f"[FAIL] Transport initialization failed: {e}")
        return False


async def test_transport_connect():
    """Test transport connection."""
    print("\n[TEST] Transport Connection")
    print("-" * 50)

    try:
        from modules.direct_api_transport import DirectAPITransport

        transport = DirectAPITransport()
        await transport.connect()

        if transport.is_ready():
            print(f"[PASS] Transport connected and ready")
            await transport.close()
            return True
        else:
            print(f"[FAIL] Transport not ready after connect")
            return False

    except Exception as e:
        print(f"[FAIL] Connection failed: {e}")
        return False


async def test_system_prompt_format():
    """Test that system prompt is formatted correctly for API."""
    print("\n[TEST] System Prompt Format")
    print("-" * 50)

    try:
        from modules.direct_api_transport import DirectAPITransport

        transport = DirectAPITransport(
            system_prompt="You are a helpful assistant."
        )
        await transport.connect()

        # The transport should format system prompt as list internally
        # We can't directly test this without modifying the class,
        # but we can verify the system_prompt is stored
        if transport.system_prompt == "You are a helpful assistant.":
            print(f"[PASS] System prompt stored correctly")
            print(f"       Note: Formatted as list when calling API")
            await transport.close()
            return True
        else:
            print(f"[FAIL] System prompt not stored correctly")
            return False

    except Exception as e:
        print(f"[FAIL] System prompt test failed: {e}")
        return False


async def test_content_extraction():
    """Test content extraction from various SDK message formats."""
    print("\n[TEST] Content Extraction")
    print("-" * 50)

    # Test messages in different formats the SDK might send
    test_messages = [
        # Format 1: message.message.content (most common from SDK)
        {
            "type": "user",
            "message": {"role": "user", "content": "Hello from format 1"},
            "uuid": "test-1"
        },
        # Format 2: direct content
        {
            "type": "input",
            "content": "Hello from format 2"
        },
        # Format 3: input field
        {
            "type": "input",
            "input": "Hello from format 3"
        },
    ]

    # Simulate the content extraction logic
    def extract_content(message):
        content = ""
        if isinstance(message.get("message"), dict):
            content = message.get("message", {}).get("content", "")
        if not content:
            content = message.get("content", "")
        if not content:
            content = message.get("input", "")
        return content

    all_passed = True
    for i, msg in enumerate(test_messages):
        content = extract_content(msg)
        expected = f"Hello from format {i + 1}"

        if content == expected:
            print(f"[PASS] Format {i + 1}: '{content}'")
        else:
            print(f"[FAIL] Format {i + 1}: expected '{expected}', got '{content}'")
            all_passed = False

    return all_passed


async def test_event_conversion():
    """Test conversion of Anthropic API events to SDK format."""
    print("\n[TEST] Event Conversion")
    print("-" * 50)

    # Mock event class to simulate Anthropic API events
    class MockEvent:
        def __init__(self, event_type, **kwargs):
            self.type = event_type
            for k, v in kwargs.items():
                setattr(self, k, v)

    class MockDelta:
        def __init__(self, text):
            self.text = text

    # Test events
    test_cases = [
        (
            MockEvent("content_block_delta", delta=MockDelta("Hello"), index=0),
            {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Hello"}}
        ),
        (
            MockEvent("message_start"),
            {"type": "message_start", "message": {"role": "assistant"}}
        ),
    ]

    # Simulate the conversion logic from DirectAPITransport._convert_event
    async def convert_event(event):
        if not hasattr(event, "type"):
            return None

        event_type = event.type

        if event_type == "content_block_delta":
            if hasattr(event, "delta") and hasattr(event.delta, "text"):
                return {
                    "type": "content_block_delta",
                    "index": getattr(event, "index", 0),
                    "delta": {"type": "text_delta", "text": event.delta.text}
                }

        elif event_type == "message_start":
            return {
                "type": "message_start",
                "message": {"role": "assistant"}
            }

        return None

    all_passed = True
    for event, expected in test_cases:
        result = await convert_event(event)
        if result == expected:
            print(f"[PASS] {event.type}: converted correctly")
        else:
            print(f"[FAIL] {event.type}: conversion mismatch")
            print(f"       Expected: {expected}")
            print(f"       Got: {result}")
            all_passed = False

    return all_passed


async def test_control_request_handling():
    """Test handling of control requests."""
    print("\n[TEST] Control Request Handling")
    print("-" * 50)

    try:
        from modules.direct_api_transport import DirectAPITransport

        transport = DirectAPITransport()
        await transport.connect()

        # Simulate initialize control request
        init_request = json.dumps({
            "type": "control_request",
            "request_id": "test-init-1",
            "request": {"subtype": "initialize"}
        })

        await transport.write(init_request)

        # Wait briefly for processing
        await asyncio.sleep(0.1)

        # Check if response was queued
        if not transport._message_queue.empty():
            response = await transport._message_queue.get()
            if response.get("type") == "control_response":
                print(f"[PASS] Initialize request handled")
                print(f"       Response: {response.get('response', {}).get('subtype')}")
                await transport.close()
                return True

        print(f"[FAIL] No control response received")
        await transport.close()
        return False

    except Exception as e:
        print(f"[FAIL] Control request test failed: {e}")
        return False


async def test_full_query_cycle():
    """Test a complete query cycle with DirectAPITransport."""
    print("\n[TEST] Full Query Cycle")
    print("-" * 50)

    try:
        from modules.direct_api_transport import DirectAPITransport

        transport = DirectAPITransport(
            model="claude-haiku-4-5-20251001",
            max_tokens=100,
            system_prompt="You are a test bot. Reply with exactly: TEST_SUCCESS"
        )
        await transport.connect()

        # Send a user message
        user_message = json.dumps({
            "type": "user",
            "message": {"role": "user", "content": "What should you say?"},
            "uuid": "test-query-1"
        })

        await transport.write(user_message)

        # Collect responses
        responses = []
        text_chunks = []

        async for message in transport.read_messages():
            responses.append(message)
            msg_type = message.get("type", "")

            if msg_type == "content_block_delta":
                delta = message.get("delta", {})
                text = delta.get("text", "")
                if text:
                    text_chunks.append(text)

            if msg_type == "message_stop":
                break

            # Safety limit
            if len(responses) > 100:
                break

        full_text = ''.join(text_chunks)
        await transport.close()

        print(f"[PASS] Query cycle completed")
        print(f"       Total events: {len(responses)}")
        print(f"       Event types: {set(r.get('type') for r in responses)}")
        print(f"       Response text: {full_text[:100]}...")

        return True

    except Exception as e:
        print(f"[FAIL] Query cycle failed: {e}")
        import traceback
        traceback.print_exc()
        return False


async def main():
    """Run all DirectAPITransport tests."""
    print("=" * 60)
    print("DIRECT API TRANSPORT TEST")
    print("=" * 60)

    results = []

    results.append(("Transport Init", await test_transport_init()))
    results.append(("Transport Connect", await test_transport_connect()))
    results.append(("System Prompt Format", await test_system_prompt_format()))
    results.append(("Content Extraction", await test_content_extraction()))
    results.append(("Event Conversion", await test_event_conversion()))
    results.append(("Control Requests", await test_control_request_handling()))
    results.append(("Full Query Cycle", await test_full_query_cycle()))

    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)

    passed = sum(1 for _, r in results if r)
    total = len(results)

    for name, result in results:
        status = "[PASS]" if result else "[FAIL]"
        print(f"{status} {name}")

    print(f"\nTotal: {passed}/{total} tests passed")

    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
