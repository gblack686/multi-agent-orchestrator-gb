# Integration Test Suite

This directory contains comprehensive test scripts for verifying all components of the Windows WSL Orchestrator system.

## Quick Start

```bash
# Run all tests
python test_full_integration.py

# Or run individual tests
python test_wsl_connection.py
python test_anthropic_api.py
python test_message_parser.py
python test_direct_api_transport.py
python test_websocket_streaming.py
```

## Test Scripts

| Script | Purpose | Prerequisites |
|--------|---------|---------------|
| `test_wsl_connection.py` | Verify WSL environment | WSL installed |
| `test_anthropic_api.py` | Test Anthropic API | ANTHROPIC_API_KEY set |
| `test_message_parser.py` | Verify parser patches | Backend dependencies |
| `test_direct_api_transport.py` | Test custom transport | Backend running in WSL |
| `test_websocket_streaming.py` | Test WebSocket events | Backend on port 9405 |
| `test_full_integration.py` | End-to-end test | All of the above |

## Test Descriptions

### test_wsl_connection.py
Verifies the Windows Subsystem for Linux is properly configured:
- WSL installed and running
- Ubuntu distribution available
- Python 3.12 installed
- Required packages installed
- Network connectivity
- ANTHROPIC_API_KEY set

### test_anthropic_api.py
Tests direct communication with the Anthropic API:
- API key validation
- Basic message requests
- System prompt formats (string vs list)
- Streaming responses
- Error handling

### test_message_parser.py
Verifies the Claude Agent SDK message parser patches:
- Parser import
- Streaming event type handlers
- Standard event types still work
- Generates patch file if needed

### test_direct_api_transport.py
Tests the custom DirectAPITransport class:
- Transport initialization
- Connection lifecycle
- System prompt handling
- Content extraction from SDK messages
- Event conversion
- Control request handling
- Full query cycle

### test_websocket_streaming.py
Tests WebSocket connectivity and event streaming:
- Connection to backend
- Heartbeat mechanism
- Chat stream events
- Event broadcasting to multiple clients

### test_full_integration.py
End-to-end integration test:
1. WSL environment check
2. Backend health check
3. Anthropic API connectivity
4. Message parser patches
5. DirectAPITransport functionality
6. WebSocket connection
7. Complete chat cycle

## Running Tests

### Prerequisites

1. **Start the backend in WSL:**
   ```bash
   wsl -d Ubuntu -e bash -l -c "cd /mnt/c/path/to/backend && uvicorn main:app --host 0.0.0.0 --port 9405"
   ```

2. **Set environment variable:**
   ```bash
   # Windows
   set ANTHROPIC_API_KEY=sk-ant-...

   # WSL
   export ANTHROPIC_API_KEY=sk-ant-...
   ```

3. **Install test dependencies:**
   ```bash
   pip install websockets aiohttp
   ```

### Run Full Test Suite

```bash
cd .claude/skills/windows-wsl-orchestrator/tests
python test_full_integration.py
```

### Expected Output

```
============================================================
FULL INTEGRATION TEST
Windows WSL Orchestrator
============================================================

[1/7] WSL Environment
--------------------------------------------------
       WSL with Ubuntu is available
       Python version: Python 3.12.3

[2/7] Backend Health
--------------------------------------------------
       Backend is healthy on port 9405

...

============================================================
INTEGRATION TEST SUMMARY
============================================================
[PASS] WSL Environment
[PASS] Backend Health
[PASS] Anthropic API
[PASS] Message Parser
[PASS] DirectAPITransport
[PASS] WebSocket Connection
[PASS] Full Chat Cycle

Total: 7/7 tests passed

============================================================
ALL INTEGRATION TESTS PASSED!
The orchestrator is fully functional.
============================================================
```

## Troubleshooting

### Test fails: "WSL not available"
- Install WSL: `wsl --install -d Ubuntu`
- Ensure WSL2: `wsl --set-default-version 2`

### Test fails: "Backend not reachable"
- Start backend: `wsl -d Ubuntu -e bash -l -c "uvicorn main:app --host 0.0.0.0 --port 9405"`
- Check firewall allows port 9405

### Test fails: "Message parser patches not applied"
- Run: `python test_message_parser.py`
- Apply patch from `references/message_parser_patched.py`

### Test fails: "No streaming response received"
- Check orchestrator_service.py handles `content_block_delta` events
- Verify WebSocket broadcasts `chat_stream` events
