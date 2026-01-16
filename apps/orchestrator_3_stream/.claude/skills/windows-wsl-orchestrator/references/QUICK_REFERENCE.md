# Quick Reference

## Start Backend (WSL)

```bash
wsl -d Ubuntu -e bash -l -c "cd /mnt/c/Users/USER/path/to/backend && uvicorn main:app --host 0.0.0.0 --port 9405 --reload"
```

## Start Frontend (Windows)

```bash
cd frontend && npm run dev
```

## Kill Stuck Backend

```bash
wsl -d Ubuntu -e bash -c "pkill -9 -f uvicorn"
```

## Apply Message Parser Patch

```bash
# Copy patched file to WSL
wsl -d Ubuntu -e bash -c "cp '/mnt/c/path/to/message_parser_patched.py' '~/.local/lib/python3.12/site-packages/claude_agent_sdk/_internal/message_parser.py'"
```

## Check Backend Logs

```bash
# If running in background
tail -100 /tmp/backend.log

# Real-time
tail -f /tmp/backend.log
```

## Test WebSocket Connection

```python
import asyncio
import websockets

async def test():
    async with websockets.connect("ws://localhost:9405/ws") as ws:
        msg = await ws.recv()
        print(msg)

asyncio.run(test())
```

## Common Fixes

### "Control request timeout: initialize"
- Run backend in WSL, not Windows
- Use DirectAPITransport

### "Unknown message type: content_block_start"
- Apply message_parser.py patch

### "'system: Input should be a valid list'"
- Format system prompt as: `system=[{"type": "text", "text": "..."}]`

### "messages.0: all messages must have non-empty content"
- Fix content extraction in DirectAPITransport
- Check `message['message']['content']` first

### "Address already in use"
- Kill old uvicorn: `pkill -9 -f uvicorn`

### No response in frontend
- Check backend logs for errors
- Verify orchestrator_service.py handles `content_block_delta`
- Confirm WebSocket broadcasts `chat_stream` events

## Environment Variables

```bash
# Required
export ANTHROPIC_API_KEY="sk-ant-..."

# Optional
export SUPABASE_URL="https://..."
export SUPABASE_ANON_KEY="..."
```

## URLs

| Service | URL |
|---------|-----|
| Frontend | http://localhost:5175 |
| Backend | http://localhost:9405 |
| WebSocket | ws://localhost:9405/ws |
| Health Check | http://localhost:9405/health |
| Orchestrator API | http://localhost:9405/api/orchestrator |
| Chat API | http://localhost:9405/api/chat |

## File Locations

| File | Purpose |
|------|---------|
| `backend/modules/direct_api_transport.py` | Custom transport bypassing CLI |
| `backend/modules/orchestrator_service.py` | Main orchestrator logic |
| `~/.local/lib/python3.12/site-packages/claude_agent_sdk/_internal/message_parser.py` | SDK parser (needs patch) |

## Test Commands

```bash
# Full integration test
python .claude/skills/windows-wsl-orchestrator/tests/test_full_integration.py

# Individual tests
python tests/test_wsl_connection.py
python tests/test_anthropic_api.py
python tests/test_message_parser.py
python tests/test_direct_api_transport.py
python tests/test_websocket_streaming.py
```
