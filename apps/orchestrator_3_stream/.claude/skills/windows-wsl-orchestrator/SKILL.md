# Windows WSL Orchestrator Skill

## Overview

This skill documents the complete system architecture for running the Multi-Agent Orchestrator on Windows using WSL (Windows Subsystem for Linux). The backend runs in WSL to avoid Windows subprocess issues, while the frontend runs on Windows.

## Current Working Architecture (2026-01-12)

```
┌─────────────────────────────────────────────────────────────────────┐
│                         WINDOWS HOST                                 │
│  ┌─────────────────────────────────────────────────────────────┐    │
│  │                    Frontend (Vite)                          │    │
│  │                   localhost:5175                            │    │
│  │  - Vue 3 TypeScript UI                                      │    │
│  │  - WebSocket client → WSL backend                           │    │
│  │  - Displays streaming responses                             │    │
│  └─────────────────────────────────────────────────────────────┘    │
│                              │                                       │
│                              │ WebSocket (ws://localhost:9405/ws)    │
│                              ▼                                       │
│  ┌─────────────────────────────────────────────────────────────┐    │
│  │                    WSL2 (Ubuntu)                            │    │
│  │  ┌─────────────────────────────────────────────────────┐   │    │
│  │  │           Backend (Uvicorn/FastAPI)                 │   │    │
│  │  │                localhost:9405                       │   │    │
│  │  │                                                     │   │    │
│  │  │  orchestrator_service.py                           │   │    │
│  │  │    ├── Handles user messages                       │   │    │
│  │  │    ├── Creates ClaudeSDKClient                     │   │    │
│  │  │    ├── Uses STANDARD SubprocessCLITransport        │   │    │
│  │  │    ├── MCP tools flow through SDK control protocol │   │    │
│  │  │    └── Streams responses via WebSocket             │   │    │
│  │  │                                                     │   │    │
│  │  │  agent_manager.py                                  │   │    │
│  │  │    ├── Creates MCP management tools                │   │    │
│  │  │    ├── create_agent, list_agents, command_agent    │   │    │
│  │  │    └── Tools registered via create_sdk_mcp_server  │   │    │
│  │  │                                                     │   │    │
│  │  │  Claude Agent SDK v0.1.19                          │   │    │
│  │  │    ├── SubprocessCLITransport (spawns Claude CLI)  │   │    │
│  │  │    ├── Query class handles control protocol        │   │    │
│  │  │    └── MCP tools routed via _handle_sdk_mcp_request│   │    │
│  │  └─────────────────────────────────────────────────────┘   │    │
│  └─────────────────────────────────────────────────────────────┘    │
│                              │                                       │
│                              │ Claude CLI subprocess                 │
│                              ▼                                       │
│  ┌─────────────────────────────────────────────────────────────┐    │
│  │                  Anthropic API                              │    │
│  │               api.anthropic.com                             │    │
│  └─────────────────────────────────────────────────────────────┘    │
└─────────────────────────────────────────────────────────────────────┘
```

## Key Insight: Why WSL is Required

The Claude Agent SDK uses **SubprocessCLITransport** by default, which spawns the Claude CLI as a subprocess. On Windows, subprocess I/O has buffering issues that cause "Control request timeout: initialize" errors. **Running the backend in WSL solves this completely.**

## Critical: Standard SDK Transport vs DirectAPITransport

### ❌ DirectAPITransport (REMOVED - Does NOT support tools)

Previously attempted workaround that bypassed the Claude CLI:
- Called Anthropic API directly
- **DID NOT pass tools to the API**
- Result: AI would output XML-like "tool calls" as text instead of executing them
- No agents were actually created

### ✅ Standard SubprocessCLITransport (CURRENT - Full tool support)

The SDK's default transport:
- Spawns Claude CLI as subprocess
- MCP tools registered via `create_sdk_mcp_server()`
- Tools flow through SDK's Query control protocol
- **Real tool execution with database persistence**

## Tool Flow Architecture

```
User Message → orchestrator_service.py
                     │
                     ▼
         ClaudeSDKClient(options)  ← MCP servers registered here
                     │
                     ▼
         SubprocessCLITransport
                     │
                     ▼
              Claude CLI subprocess
                     │
                     ▼
         Anthropic API (with tools!)
                     │
                     ▼
         Tool Use Response (tool_use block)
                     │
                     ▼
         Query._handle_sdk_mcp_request()
                     │
                     ▼
         agent_manager.create_agent_tool()
                     │
                     ▼
         Database: INSERT INTO agents...
```

## Setup Instructions

### Prerequisites

1. **WSL2 with Ubuntu** installed and running
2. **Python 3.12** in WSL with packages installed:
   - `claude-agent-sdk==0.1.19`
   - `anthropic`
   - `uvicorn`, `fastapi`, `asyncpg`, etc.
3. **ANTHROPIC_API_KEY** environment variable set in WSL
4. **Node.js** on Windows for frontend

### Step 1: Verify WSL Setup

```bash
# Check WSL distributions
wsl -l -v

# Should show Ubuntu running with VERSION 2
```

### Step 2: Start Backend in WSL

```bash
# Kill any existing backend
wsl -d Ubuntu -e bash -c "pkill -9 -f uvicorn"

# Start backend
wsl -d Ubuntu -e bash -c "cd /mnt/c/Users/USER/path/to/backend && python3 -m uvicorn main:app --host 0.0.0.0 --port 9405 --reload"
```

### Step 3: Start Frontend (Windows)

```bash
cd frontend && npm run dev
```

### Step 4: Verify Tools Work

1. Open http://localhost:5175
2. Send message: "create an agent named test-agent to say hello"
3. Verify:
   - Agent appears in AGENTS panel (Active: 1)
   - Tool execution shown in chat (not XML text)
   - Database has agent record

## Verification Test Script

Create `tests/test_tool_execution.py`:

```python
#!/usr/bin/env python3
"""
Test that MCP tools execute properly through the SDK.
This validates the fix for DirectAPITransport removal.
"""

import asyncio
import aiohttp
import json

BACKEND_URL = "http://localhost:9405"
WS_URL = "ws://localhost:9405/ws"

async def test_agent_creation():
    """Test that create_agent tool actually creates an agent in the database."""

    print("=" * 60)
    print("TEST: Agent Creation via MCP Tool")
    print("=" * 60)

    # Connect WebSocket
    async with aiohttp.ClientSession() as session:
        async with session.ws_connect(WS_URL) as ws:
            print("✓ WebSocket connected")

            # Send chat message to create agent
            await session.post(
                f"{BACKEND_URL}/api/chat",
                json={"message": "create an agent named verification-test-agent"}
            )
            print("✓ Chat message sent")

            # Wait for response with timeout
            agent_created = False
            timeout = 30

            async def listen():
                nonlocal agent_created
                async for msg in ws:
                    if msg.type == aiohttp.WSMsgType.TEXT:
                        data = json.loads(msg.data)
                        if data.get("type") == "agent_created":
                            agent_created = True
                            return data
                        elif data.get("type") == "orchestrator_chat":
                            content = data.get("message", {}).get("message", "")
                            # Check for XML-like fake tool calls (BAD)
                            if "<invoke" in content or "<function_calls>" in content:
                                print("✗ FAILED: Detected fake XML tool call in response")
                                print(f"  Response contains: {content[:200]}...")
                                return None

            try:
                result = await asyncio.wait_for(listen(), timeout=timeout)
                if agent_created:
                    print("✓ Agent created successfully via MCP tool")
                    print(f"  Agent ID: {result.get('agent', {}).get('id')}")
                    print(f"  Agent Name: {result.get('agent', {}).get('name')}")
                    return True
            except asyncio.TimeoutError:
                print(f"✗ Timeout waiting for agent creation ({timeout}s)")
                return False

    return agent_created

async def test_database_verification():
    """Verify agent exists in database."""

    print("\n" + "=" * 60)
    print("TEST: Database Verification")
    print("=" * 60)

    async with aiohttp.ClientSession() as session:
        async with session.get(f"{BACKEND_URL}/list_agents") as resp:
            if resp.status == 200:
                data = await resp.json()
                agents = data.get("agents", [])
                test_agent = next(
                    (a for a in agents if "verification-test" in a.get("name", "")),
                    None
                )
                if test_agent:
                    print(f"✓ Agent found in database")
                    print(f"  ID: {test_agent.get('id')}")
                    print(f"  Status: {test_agent.get('status')}")
                    return True
                else:
                    print("✗ Agent NOT found in database")
                    print(f"  Available agents: {[a.get('name') for a in agents]}")
                    return False
            else:
                print(f"✗ Failed to list agents: HTTP {resp.status}")
                return False

async def main():
    print("\n" + "=" * 60)
    print("MULTI-AGENT ORCHESTRATOR TOOL EXECUTION TEST")
    print("=" * 60 + "\n")

    # Run tests
    tool_test = await test_agent_creation()
    db_test = await test_database_verification()

    # Summary
    print("\n" + "=" * 60)
    print("TEST SUMMARY")
    print("=" * 60)
    print(f"Tool Execution: {'PASS' if tool_test else 'FAIL'}")
    print(f"Database Verify: {'PASS' if db_test else 'FAIL'}")
    print("=" * 60)

    return tool_test and db_test

if __name__ == "__main__":
    success = asyncio.run(main())
    exit(0 if success else 1)
```

## Troubleshooting

### Issue: "Active: 0" despite creating agents

**Symptoms:**
- Orchestrator says it created an agent
- Response contains XML-like `<invoke>` or `<function_calls>` text
- No agents appear in the AGENTS panel
- Database `agents` table is empty

**Cause:** DirectAPITransport was being used, which bypasses tool execution.

**Solution:** Ensure standard SDK transport is used:
```python
# CORRECT - Use default transport (SubprocessCLITransport)
async with ClaudeSDKClient(options=options) as client:
    await client.query(message)

# WRONG - DirectAPITransport bypasses tools
transport = DirectAPITransport(...)
async with ClaudeSDKClient(options=options, transport=transport) as client:
    await client.query(message)
```

### Issue: "Control request timeout: initialize" on Windows

**Cause:** Windows subprocess I/O buffering issues with Claude CLI.

**Solution:** Run backend in WSL:
```bash
wsl -d Ubuntu -e bash -c "cd /mnt/c/.../backend && python3 -m uvicorn main:app --host 0.0.0.0 --port 9405"
```

### Issue: "Address already in use" when starting backend

**Cause:** Previous uvicorn process still running.

**Solution:**
```bash
wsl -d Ubuntu -e bash -c "pkill -9 -f uvicorn"
```

### Issue: Cost shows $0.00

**Cause:** `toFixed(2)` rounds small costs to zero.

**Solution:** Smart cost formatter in `useHeaderBar.ts`:
```typescript
const formatCost = (cost: number): string => {
  if (cost < 0.01) return cost.toFixed(4);      // $0.0012
  else if (cost < 1) return cost.toFixed(3);    // $0.123
  else return cost.toFixed(2);                   // $1.23
};
```

### Issue: AI hallucinating incorrect values

**Symptoms:** AI reports wrong cost, wrong model, or wrong token counts.

**Cause:** LLMs may interpret/summarize instead of reading literally.

**Solution:** Always trust frontend display over AI text. Frontend reads directly from database via WebSocket.

## Files Reference

| File | Location | Purpose |
|------|----------|---------|
| `orchestrator_service.py` | `backend/modules/` | Main orchestrator logic, uses ClaudeSDKClient |
| `agent_manager.py` | `backend/modules/` | Creates MCP tools for agent management |
| `config.py` | `backend/modules/` | Model settings (DEFAULT_MODEL = haiku) |
| `useHeaderBar.ts` | `frontend/src/composables/` | Cost/token display formatting |
| `orchestratorStore.ts` | `frontend/src/stores/` | WebSocket event handling |
| `direct_api_transport.py.bak` | `backend/modules/` | ARCHIVED - Do not use |

## Historical Note: DirectAPITransport

**Created:** 2026-01-11 as a workaround for Windows subprocess issues.

**Removed:** 2026-01-12 because it bypassed MCP tool execution entirely.

**Archive:** Kept as `direct_api_transport.py.bak` for reference.

**Lesson learned:** The SDK's SubprocessCLITransport is required for MCP tools to work. The solution is to run in WSL, not to bypass the CLI.

## Quick Verification Checklist

After any changes, verify the system works:

- [ ] Backend running in WSL (`wsl -d Ubuntu -e pgrep uvicorn`)
- [ ] Frontend connected (header shows "Connected")
- [ ] Send test message: "create an agent named test"
- [ ] Verify Active count increments (Active: 1)
- [ ] Verify agent in database: `SELECT * FROM agents WHERE archived=false`
- [ ] Verify NO XML in chat response (no `<invoke>` or `<function_calls>`)
- [ ] Verify cost updates (Cost: $0.xxx)

## Related Documentation

- [Diagnostics Guide](references/DIAGNOSTICS_GUIDE.md) - Database queries, log analysis
- [Quick Reference](references/QUICK_REFERENCE.md) - Common commands
- [Test Suite](tests/README.md) - All test scripts
