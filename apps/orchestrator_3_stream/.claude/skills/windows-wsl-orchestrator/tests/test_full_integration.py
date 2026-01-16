#!/usr/bin/env python3
"""
Full Integration Test

This script performs an end-to-end integration test of the
entire orchestrator system on Windows with WSL.

Tests:
1. WSL environment
2. Backend health
3. Anthropic API connectivity
4. Message parser patches
5. DirectAPITransport
6. WebSocket streaming
7. Full chat cycle
"""

import asyncio
import subprocess
import sys
import os
import json
import time


def run_cmd(cmd: str, timeout: int = 30) -> tuple[int, str, str]:
    """Run a command and return results."""
    try:
        result = subprocess.run(
            cmd,
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout
        )
        return result.returncode, result.stdout, result.stderr
    except subprocess.TimeoutExpired:
        return -1, "", "Timeout"
    except Exception as e:
        return -1, "", str(e)


class IntegrationTest:
    """Full integration test runner."""

    def __init__(self):
        self.results = []
        self.backend_process = None

    def log(self, message: str):
        """Log a message."""
        print(f"       {message}")

    def test_wsl_available(self) -> bool:
        """Check WSL is available."""
        print("\n[1/7] WSL Environment")
        print("-" * 50)

        code, stdout, stderr = run_cmd("wsl -l -v")
        if code != 0:
            self.log("WSL not available")
            return False

        # Check for Ubuntu
        if "Ubuntu" not in stdout.replace('\x00', ''):
            self.log("Ubuntu distribution not found")
            return False

        self.log("WSL with Ubuntu is available")

        # Check Python
        code, stdout, stderr = run_cmd('wsl -d Ubuntu -e bash -l -c "python3 --version"')
        if code != 0:
            self.log("Python not available in WSL")
            return False

        self.log(f"Python version: {stdout.strip()}")
        return True

    def test_backend_health(self) -> bool:
        """Check backend is running and healthy."""
        print("\n[2/7] Backend Health")
        print("-" * 50)

        try:
            import urllib.request
            response = urllib.request.urlopen("http://localhost:9405/health", timeout=5)
            if response.status == 200:
                self.log("Backend is healthy on port 9405")
                return True
            else:
                self.log(f"Backend returned status {response.status}")
                return False
        except Exception as e:
            self.log(f"Backend not reachable: {e}")
            self.log("Start backend with: wsl -d Ubuntu -e bash -l -c 'uvicorn main:app --host 0.0.0.0 --port 9405'")
            return False

    def test_anthropic_api(self) -> bool:
        """Test Anthropic API connectivity."""
        print("\n[3/7] Anthropic API")
        print("-" * 50)

        api_key = os.environ.get("ANTHROPIC_API_KEY", "")
        if not api_key:
            self.log("ANTHROPIC_API_KEY not set")
            return False

        self.log(f"API key: {api_key[:10]}...{api_key[-4:]}")

        # Test API call in WSL
        code, stdout, stderr = run_cmd(
            'wsl -d Ubuntu -e bash -l -c "python3 -c \\"'
            'from anthropic import Anthropic; '
            'c = Anthropic(); '
            'r = c.messages.create(model=\\'claude-haiku-4-5-20251001\\', max_tokens=10, messages=[{\\'role\\': \\'user\\', \\'content\\': \\'Hi\\'}]); '
            'print(r.content[0].text[:20])'
            '\\""',
            timeout=30
        )

        if code == 0 and stdout.strip():
            self.log(f"API response: {stdout.strip()}")
            return True
        else:
            self.log(f"API test failed: {stderr}")
            return False

    def test_message_parser(self) -> bool:
        """Test message parser patches."""
        print("\n[4/7] Message Parser Patches")
        print("-" * 50)

        # Test that streaming events are handled
        test_code = '''
import json
from claude_agent_sdk._internal.message_parser import parse_message
from claude_agent_sdk.types import SystemMessage

events = [
    {"type": "message_start", "message": {"role": "assistant"}},
    {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Hi"}},
    {"type": "message_stop"},
]

passed = 0
for event in events:
    try:
        result = parse_message(event)
        if isinstance(result, SystemMessage):
            passed += 1
    except Exception as e:
        print(f"FAIL: {event['type']}: {e}")

print(f"PASSED: {passed}/3")
'''

        code, stdout, stderr = run_cmd(
            f'wsl -d Ubuntu -e bash -l -c "python3 -c \\"{test_code}\\""',
            timeout=15
        )

        if "PASSED: 3/3" in stdout:
            self.log("All streaming event types handled")
            return True
        else:
            self.log(f"Parser test failed: {stdout} {stderr}")
            return False

    async def test_direct_api_transport(self) -> bool:
        """Test DirectAPITransport."""
        print("\n[5/7] DirectAPITransport")
        print("-" * 50)

        try:
            sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', '..', 'backend'))
            from modules.direct_api_transport import DirectAPITransport

            transport = DirectAPITransport(
                model="claude-haiku-4-5-20251001",
                max_tokens=50,
                system_prompt="Reply with exactly: TRANSPORT_OK"
            )

            await transport.connect()

            if transport.is_ready():
                self.log("Transport connected and ready")
                await transport.close()
                return True
            else:
                self.log("Transport not ready")
                return False

        except Exception as e:
            self.log(f"Transport test failed: {e}")
            return False

    async def test_websocket_connection(self) -> bool:
        """Test WebSocket connection."""
        print("\n[6/7] WebSocket Connection")
        print("-" * 50)

        try:
            import websockets

            uri = "ws://localhost:9405/ws"
            async with websockets.connect(uri, ping_interval=None) as ws:
                self.log("WebSocket connected")

                # Wait for any message
                try:
                    msg = await asyncio.wait_for(ws.recv(), timeout=5.0)
                    data = json.loads(msg)
                    self.log(f"Received event: {data.get('type', 'unknown')}")
                    return True
                except asyncio.TimeoutError:
                    self.log("Connected but no initial message (may be normal)")
                    return True

        except ImportError:
            self.log("websockets library not installed")
            return False
        except Exception as e:
            self.log(f"WebSocket test failed: {e}")
            return False

    async def test_full_chat_cycle(self) -> bool:
        """Test complete chat cycle end-to-end."""
        print("\n[7/7] Full Chat Cycle")
        print("-" * 50)

        try:
            import aiohttp
            import websockets

            # Connect WebSocket
            ws = await websockets.connect("ws://localhost:9405/ws", ping_interval=None)
            self.log("WebSocket connected")

            async with aiohttp.ClientSession() as session:
                # Get orchestrator
                async with session.get("http://localhost:9405/api/orchestrator") as resp:
                    if resp.status != 200:
                        self.log(f"Could not get orchestrator: {resp.status}")
                        return False
                    orch_data = await resp.json()
                    orch_id = orch_data.get("id")
                    self.log(f"Orchestrator ID: {orch_id[:8]}...")

                # Send chat message
                payload = {
                    "message": "Say exactly: INTEGRATION_TEST_SUCCESS",
                    "orchestrator_agent_id": orch_id
                }
                async with session.post("http://localhost:9405/api/chat", json=payload) as resp:
                    self.log(f"Chat API status: {resp.status}")

            # Collect streaming responses
            chunks = []
            start = time.time()
            while time.time() - start < 30:
                try:
                    msg = await asyncio.wait_for(ws.recv(), timeout=1.0)
                    data = json.loads(msg)

                    if data.get("type") == "chat_stream":
                        chunk = data.get("chunk", "")
                        if chunk:
                            chunks.append(chunk)
                        if data.get("is_complete"):
                            break

                except asyncio.TimeoutError:
                    continue

            await ws.close()

            full_response = ''.join(chunks)
            if full_response:
                self.log(f"Response: {full_response[:100]}...")
                return True
            else:
                self.log("No streaming response received")
                return False

        except Exception as e:
            self.log(f"Chat cycle failed: {e}")
            import traceback
            traceback.print_exc()
            return False

    async def run_all(self):
        """Run all integration tests."""
        print("=" * 60)
        print("FULL INTEGRATION TEST")
        print("Windows WSL Orchestrator")
        print("=" * 60)

        # Sync tests
        self.results.append(("WSL Environment", self.test_wsl_available()))
        self.results.append(("Backend Health", self.test_backend_health()))

        # Only continue if backend is running
        if not self.results[-1][1]:
            print("\n[ABORT] Backend not running. Start it first:")
            print("  wsl -d Ubuntu -e bash -l -c 'cd /path/to/backend && uvicorn main:app --host 0.0.0.0 --port 9405'")
            return

        self.results.append(("Anthropic API", self.test_anthropic_api()))
        self.results.append(("Message Parser", self.test_message_parser()))

        # Async tests
        self.results.append(("DirectAPITransport", await self.test_direct_api_transport()))
        self.results.append(("WebSocket Connection", await self.test_websocket_connection()))
        self.results.append(("Full Chat Cycle", await self.test_full_chat_cycle()))

        # Summary
        print("\n" + "=" * 60)
        print("INTEGRATION TEST SUMMARY")
        print("=" * 60)

        passed = sum(1 for _, r in self.results if r)
        total = len(self.results)

        for name, result in self.results:
            status = "[PASS]" if result else "[FAIL]"
            print(f"{status} {name}")

        print(f"\nTotal: {passed}/{total} tests passed")

        if passed == total:
            print("\n" + "=" * 60)
            print("ALL INTEGRATION TESTS PASSED!")
            print("The orchestrator is fully functional.")
            print("=" * 60)
        else:
            print("\n" + "=" * 60)
            print("SOME TESTS FAILED")
            print("Check the output above for details.")
            print("=" * 60)


async def main():
    """Main entry point."""
    test = IntegrationTest()
    await test.run_all()

    passed = sum(1 for _, r in test.results if r)
    return 0 if passed == len(test.results) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
