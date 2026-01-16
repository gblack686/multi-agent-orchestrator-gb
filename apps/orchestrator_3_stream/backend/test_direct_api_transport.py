#!/usr/bin/env python3
"""
Quick test to verify DirectAPITransport workaround is working
"""

import asyncio
import os
from pathlib import Path
from claude_agent_sdk import ClaudeSDKClient, ClaudeAgentOptions
from modules.direct_api_transport import DirectAPITransport

# Load environment variables
from dotenv import load_dotenv
env_file = Path(__file__).parent.parent / ".env"
load_dotenv(env_file)

print("=" * 70)
print("TESTING DIRECTAPITRANSPORT WORKAROUND")
print("=" * 70)
print(f"API Key loaded: {'Yes' if os.getenv('ANTHROPIC_API_KEY') else 'No'}")
print()


async def test_direct_api_transport():
    """Test DirectAPITransport bypassing subprocess"""
    print("🧪 Test: DirectAPITransport with minimal configuration")
    print("-" * 70)

    options = ClaudeAgentOptions(
        system_prompt="You are a helpful assistant.",
        model="claude-haiku-4-5-20251001",
        cwd=os.getcwd()
    )

    # Create DirectAPITransport
    transport = DirectAPITransport(
        api_key=os.environ.get("ANTHROPIC_API_KEY"),
        model=options.model
    )

    print(f"System prompt: {options.system_prompt}")
    print(f"Model: {options.model}")
    print(f"Transport: DirectAPITransport (bypasses subprocess)")
    print()

    try:
        print("Creating SDK client with DirectAPITransport...")
        async with ClaudeSDKClient(options=options, transport=transport) as client:
            print("✅ Client created successfully!")
            print()
            print("Sending test query...")

            await client.query("Respond with exactly: 'DirectAPITransport is working!'")

            print("Waiting for response...")
            async for message in client.receive_response():
                if hasattr(message, 'text'):
                    print()
                    print("=" * 70)
                    print("✅ SUCCESS! Response received:")
                    print("-" * 70)
                    print(message.text)
                    print("=" * 70)
                    return True

    except Exception as e:
        print()
        print("=" * 70)
        print(f"❌ FAILED: {e}")
        print("=" * 70)
        import traceback
        traceback.print_exc()
        return False


async def main():
    success = await test_direct_api_transport()

    print()
    if success:
        print("✅ CONCLUSION: DirectAPITransport is working!")
        print("   The Windows subprocess bug has been bypassed successfully.")
        print("   Your orchestrator should now work.")
    else:
        print("❌ CONCLUSION: DirectAPITransport failed")
        print("   Check the error above for details.")

    print("=" * 70)


if __name__ == "__main__":
    asyncio.run(main())
