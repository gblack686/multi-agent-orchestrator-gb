#!/usr/bin/env python3
"""
Test Claude Agent SDK with MINIMAL configuration to isolate Windows subprocess bug.

This test bypasses all complexity to determine if the issue is:
A) Fundamental Windows subprocess problem
B) Caused by large system prompts / complex options
"""

import asyncio
import os
from pathlib import Path
from claude_agent_sdk import ClaudeSDKClient, ClaudeAgentOptions

# Load environment variables
from dotenv import load_dotenv
env_file = Path(__file__).parent.parent / ".env"
load_dotenv(env_file)

print(f"API Key loaded: {'Yes' if os.getenv('ANTHROPIC_API_KEY') else 'No'}")
print(f"Working directory: {os.getcwd()}")
print("-" * 70)


async def test_minimal_config():
    """Test with absolutely minimal configuration"""
    print("\n🧪 TEST 1: MINIMAL CONFIGURATION")
    print("=" * 70)

    options = ClaudeAgentOptions(
        system_prompt="You are a helpful assistant.",  # Tiny: 34 chars
        model="claude-haiku-4-5-20251001",
        cwd=os.getcwd()
        # NO hooks
        # NO mcp_tools
        # NO resume
    )

    print(f"System prompt length: {len(options.system_prompt)} chars")
    print(f"Model: {options.model}")
    print(f"Working dir: {options.cwd}")
    print(f"Hooks: None")
    print(f"MCP tools: None")
    print()

    try:
        print("Creating SDK client...")
        async with ClaudeSDKClient(options=options) as client:
            print("✅ Client created successfully!")
            print("Sending test query...")

            await client.query("Say 'Hello from minimal test' and nothing else.")

            print("Waiting for response...")
            async for message in client.receive_response():
                if hasattr(message, 'text'):
                    print(f"✅ Response received: {message.text}")
                    return True

    except Exception as e:
        print(f"❌ FAILED: {e}")
        return False


async def test_medium_prompt():
    """Test with medium-sized prompt (5KB)"""
    print("\n🧪 TEST 2: MEDIUM PROMPT (5KB)")
    print("=" * 70)

    # Create a 5KB system prompt
    medium_prompt = "You are a helpful coding assistant. " * 140  # ~5KB

    options = ClaudeAgentOptions(
        system_prompt=medium_prompt,
        model="claude-haiku-4-5-20251001",
        cwd=os.getcwd()
    )

    print(f"System prompt length: {len(options.system_prompt)} chars")
    print()

    try:
        print("Creating SDK client...")
        async with ClaudeSDKClient(options=options) as client:
            print("✅ Client created successfully!")
            print("Sending test query...")

            await client.query("Say 'Hello from medium test' and nothing else.")

            print("Waiting for response...")
            async for message in client.receive_response():
                if hasattr(message, 'text'):
                    print(f"✅ Response received: {message.text}")
                    return True

    except Exception as e:
        print(f"❌ FAILED: {e}")
        return False


async def test_large_prompt():
    """Test with large prompt (25KB) like orchestrator"""
    print("\n🧪 TEST 3: LARGE PROMPT (25KB)")
    print("=" * 70)

    # Create a 25KB system prompt
    large_prompt = "You are a helpful coding assistant. " * 700  # ~25KB

    options = ClaudeAgentOptions(
        system_prompt=large_prompt,
        model="claude-haiku-4-5-20251001",
        cwd=os.getcwd()
    )

    print(f"System prompt length: {len(options.system_prompt)} chars")
    print()

    try:
        print("Creating SDK client...")
        async with ClaudeSDKClient(options=options) as client:
            print("✅ Client created successfully!")
            print("Sending test query...")

            await client.query("Say 'Hello from large test' and nothing else.")

            print("Waiting for response...")
            async for message in client.receive_response():
                if hasattr(message, 'text'):
                    print(f"✅ Response received: {message.text}")
                    return True

    except Exception as e:
        print(f"❌ FAILED: {e}")
        return False


async def main():
    print("\n" + "=" * 70)
    print("CLAUDE AGENT SDK - WINDOWS SUBPROCESS ISOLATION TEST")
    print("=" * 70)
    print("Goal: Determine if failure correlates with system prompt size")
    print()

    results = {}

    # Test 1: Minimal
    results['minimal'] = await test_minimal_config()
    await asyncio.sleep(2)

    # Test 2: Medium
    results['medium'] = await test_medium_prompt()
    await asyncio.sleep(2)

    # Test 3: Large
    results['large'] = await test_large_prompt()

    # Summary
    print("\n" + "=" * 70)
    print("RESULTS SUMMARY")
    print("=" * 70)
    print(f"Minimal config (34 chars):     {'✅ PASS' if results['minimal'] else '❌ FAIL'}")
    print(f"Medium prompt (~5KB):           {'✅ PASS' if results['medium'] else '❌ FAIL'}")
    print(f"Large prompt (~25KB):           {'✅ PASS' if results['large'] else '❌ FAIL'}")
    print()

    # Analysis
    if all(results.values()):
        print("✅ CONCLUSION: All tests passed!")
        print("   Bug is NOT related to system prompt size.")
        print("   Issue must be in hooks, MCP tools, or other complex options.")
    elif results['minimal'] and not results['large']:
        print("⚠️  CONCLUSION: Size correlation confirmed!")
        print("   Bug IS related to system prompt size.")
        print("   Windows subprocess buffers cannot handle large payloads.")
    elif not results['minimal']:
        print("❌ CONCLUSION: Fundamental Windows subprocess bug!")
        print("   Even minimal configuration fails.")
        print("   SDK v0.1.19 fix is insufficient for Windows.")
    else:
        print("🤔 CONCLUSION: Mixed results - requires further investigation.")

    print("=" * 70)


if __name__ == "__main__":
    asyncio.run(main())
