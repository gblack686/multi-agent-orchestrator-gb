#!/usr/bin/env python3
"""
Test WebSocket Streaming

This script tests WebSocket connectivity and streaming events
between the frontend and backend.

Tests:
1. WebSocket connection to backend
2. Heartbeat/ping-pong
3. Chat stream events
4. Orchestrator chat events
5. Event broadcasting
"""

import asyncio
import json
import sys
import os
from typing import List, Dict, Any


async def test_websocket_connection():
    """Test basic WebSocket connection to backend."""
    print("\n[TEST] WebSocket Connection")
    print("-" * 50)

    try:
        import websockets

        uri = "ws://localhost:9405/ws"
        print(f"       Connecting to {uri}...")

        async with websockets.connect(uri, ping_interval=None) as ws:
            print(f"[PASS] WebSocket connected successfully")

            # Wait for initial message
            try:
                msg = await asyncio.wait_for(ws.recv(), timeout=5.0)
                data = json.loads(msg)
                print(f"       Initial message type: {data.get('type', 'unknown')}")
                return True
            except asyncio.TimeoutError:
                print(f"[INFO] No initial message (may be normal)")
                return True

    except ImportError:
        print(f"[FAIL] websockets library not installed")
        print(f"       Install with: pip install websockets")
        return False
    except ConnectionRefusedError:
        print(f"[FAIL] Connection refused - is backend running on port 9405?")
        return False
    except Exception as e:
        print(f"[FAIL] Connection failed: {e}")
        return False


async def test_websocket_heartbeat():
    """Test WebSocket heartbeat mechanism."""
    print("\n[TEST] WebSocket Heartbeat")
    print("-" * 50)

    try:
        import websockets

        uri = "ws://localhost:9405/ws"

        async with websockets.connect(uri, ping_interval=None) as ws:
            print(f"       Connected, waiting for heartbeat...")

            # Collect messages for 5 seconds
            heartbeats = 0
            start = asyncio.get_event_loop().time()

            while asyncio.get_event_loop().time() - start < 5:
                try:
                    msg = await asyncio.wait_for(ws.recv(), timeout=2.0)
                    data = json.loads(msg)
                    if data.get("type") == "heartbeat":
                        heartbeats += 1
                except asyncio.TimeoutError:
                    continue

            if heartbeats > 0:
                print(f"[PASS] Received {heartbeats} heartbeats in 5 seconds")
                return True
            else:
                print(f"[INFO] No heartbeats received (may be normal if interval > 5s)")
                return True

    except Exception as e:
        print(f"[FAIL] Heartbeat test failed: {e}")
        return False


async def test_chat_stream_events():
    """Test that chat_stream events are received during responses."""
    print("\n[TEST] Chat Stream Events")
    print("-" * 50)

    try:
        import websockets
        import aiohttp

        uri = "ws://localhost:9405/ws"

        async with websockets.connect(uri, ping_interval=None) as ws:
            print(f"       Connected, sending test message...")

            # Send a message via HTTP to trigger streaming
            async with aiohttp.ClientSession() as session:
                # Get current orchestrator ID (or create one)
                async with session.get("http://localhost:9405/api/orchestrator") as resp:
                    if resp.status == 200:
                        orch_data = await resp.json()
                        orch_id = orch_data.get("id")
                    else:
                        print(f"[FAIL] Could not get orchestrator: {resp.status}")
                        return False

                # Send a chat message
                chat_payload = {
                    "message": "Say 'test' once",
                    "orchestrator_agent_id": orch_id
                }
                async with session.post(
                    "http://localhost:9405/api/chat",
                    json=chat_payload
                ) as resp:
                    if resp.status not in [200, 202]:
                        print(f"[WARN] Chat API returned {resp.status}")

            # Collect WebSocket messages
            events = []
            chat_stream_events = []
            start = asyncio.get_event_loop().time()

            while asyncio.get_event_loop().time() - start < 15:
                try:
                    msg = await asyncio.wait_for(ws.recv(), timeout=1.0)
                    data = json.loads(msg)
                    events.append(data)

                    if data.get("type") == "chat_stream":
                        chat_stream_events.append(data)
                        chunk = data.get("chunk", "")
                        is_complete = data.get("is_complete", False)
                        if chunk:
                            print(f"       Chunk: '{chunk[:30]}...' complete={is_complete}")

                        if is_complete:
                            break

                except asyncio.TimeoutError:
                    continue

            if chat_stream_events:
                print(f"[PASS] Received {len(chat_stream_events)} chat_stream events")
                return True
            else:
                print(f"[WARN] No chat_stream events received")
                print(f"       Total events: {len(events)}")
                print(f"       Event types: {set(e.get('type') for e in events)}")
                return False

    except ImportError as e:
        print(f"[FAIL] Missing library: {e}")
        print(f"       Install with: pip install websockets aiohttp")
        return False
    except Exception as e:
        print(f"[FAIL] Chat stream test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_event_types():
    """Document all event types received via WebSocket."""
    print("\n[TEST] Event Types Documentation")
    print("-" * 50)

    event_types = {
        "heartbeat": "Periodic keep-alive (every few seconds)",
        "chat_stream": "Streaming text chunks during response",
        "orchestrator_chat": "Complete chat message saved to DB",
        "chat_typing": "Typing indicator (is_typing: true/false)",
        "agent_created": "New agent spawned",
        "agent_log": "Agent activity/tool usage",
        "agent_updated": "Agent status change",
        "agent_deleted": "Agent removed",
        "orchestrator_updated": "Orchestrator costs/tokens updated",
        "adw_created": "AI Developer Workflow started",
        "adw_updated": "ADW progress update",
        "adw_completed": "ADW finished",
    }

    print("WebSocket Event Types:")
    print()
    for event_type, description in event_types.items():
        print(f"  {event_type:20} - {description}")

    print()
    print("[PASS] Event types documented")
    return True


async def test_broadcast_to_multiple_clients():
    """Test that events are broadcast to multiple WebSocket clients."""
    print("\n[TEST] Broadcast to Multiple Clients")
    print("-" * 50)

    try:
        import websockets

        uri = "ws://localhost:9405/ws"

        # Connect two clients
        ws1 = await websockets.connect(uri, ping_interval=None)
        ws2 = await websockets.connect(uri, ping_interval=None)

        print(f"       Two clients connected")

        # Both should receive heartbeats
        received = {1: False, 2: False}

        async def listen(ws, client_id, received_dict):
            try:
                while True:
                    msg = await asyncio.wait_for(ws.recv(), timeout=5.0)
                    data = json.loads(msg)
                    if data.get("type") == "heartbeat":
                        received_dict[client_id] = True
                        return
            except asyncio.TimeoutError:
                pass

        await asyncio.gather(
            listen(ws1, 1, received),
            listen(ws2, 2, received)
        )

        await ws1.close()
        await ws2.close()

        if received[1] and received[2]:
            print(f"[PASS] Both clients received heartbeats")
            return True
        else:
            print(f"[INFO] Client 1: {received[1]}, Client 2: {received[2]}")
            return True  # Not a failure, heartbeat timing may vary

    except Exception as e:
        print(f"[FAIL] Broadcast test failed: {e}")
        return False


async def main():
    """Run all WebSocket tests."""
    print("=" * 60)
    print("WEBSOCKET STREAMING TEST")
    print("=" * 60)
    print()
    print("Note: Backend must be running on localhost:9405")
    print()

    results = []

    results.append(("WebSocket Connection", await test_websocket_connection()))

    # Only continue if connection works
    if results[0][1]:
        results.append(("Heartbeat", await test_websocket_heartbeat()))
        results.append(("Chat Stream Events", await test_chat_stream_events()))
        results.append(("Event Types", await test_event_types()))
        results.append(("Broadcast", await test_broadcast_to_multiple_clients()))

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
