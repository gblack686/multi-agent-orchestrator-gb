#!/usr/bin/env python3
"""Test to see what command the SDK tries to spawn"""

import asyncio
from claude_agent_sdk import ClaudeSDKClient, ClaudeAgentOptions

# Monkey-patch anyio.open_process to capture the command
original_open_process = None

async def capture_open_process(*args, **kwargs):
    """Capture the command being spawned"""
    print(f"\n{'='*70}")
    print(f"CAPTURED SUBPROCESS COMMAND:")
    print(f"{'='*70}")
    print(f"Args: {args}")
    print(f"Kwargs: {kwargs}")
    if args:
        print(f"\nCommand: {args[0]}")
    print(f"{'='*70}\n")

    # Don't actually spawn it, just raise an exception
    raise RuntimeError("Captured command - not actually spawning")

async def test():
    # Monkey-patch
    import anyio
    global original_open_process
    original_open_process = anyio.open_process
    anyio.open_process = capture_open_process

    try:
        options = ClaudeAgentOptions(
            system_prompt="Test",
            model="claude-haiku-4-5-20251001"
        )

        async with ClaudeSDKClient(options=options) as client:
            pass
    except RuntimeError as e:
        print(f"✅ Captured: {e}")
    finally:
        # Restore
        anyio.open_process = original_open_process

if __name__ == "__main__":
    asyncio.run(test())
