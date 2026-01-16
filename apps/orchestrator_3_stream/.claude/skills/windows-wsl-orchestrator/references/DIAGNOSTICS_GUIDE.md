# Diagnostics & Troubleshooting Guide

## Quick Diagnostic Commands

### 1. Check Database Values (Ground Truth)
```sql
-- Query via Supabase MCP or psql
SELECT id, session_id, input_tokens, output_tokens, total_cost, status, updated_at
FROM orchestrator_agents
WHERE archived = false
ORDER BY updated_at DESC
LIMIT 1;
```

### 2. Backend Health Check
```bash
curl http://localhost:9405/health
```

### 3. Check Backend Logs (WSL)
```bash
# Real-time logs
wsl -d Ubuntu -e bash -c "tail -f /tmp/backend.log"

# Last 100 lines
wsl -d Ubuntu -e bash -c "tail -100 /tmp/backend.log"
```

### 4. Check Running Processes
```bash
# Backend (uvicorn)
wsl -d Ubuntu -e bash -c "pgrep -f uvicorn && echo 'Running' || echo 'NOT running'"

# Kill stuck backend
wsl -d Ubuntu -e bash -c "pkill -9 -f uvicorn"
```

---

## Orchestrator Tools Reference

### Available Tools
| Tool | Purpose | Parameters |
|------|---------|------------|
| `report_cost()` | Get session costs & tokens | None |
| `list_agents()` | List all subagents | None |
| `create_agent(name, system_prompt, ...)` | Create a subagent | name, system_prompt, working_dir, tools |
| `command_agent(agent_name, command)` | Send command to agent | agent_name, command |
| `check_agent_status(agent_name, ...)` | Check agent status | agent_name, tail_count, offset, verbose_logs |
| `delete_agent(agent_name)` | Delete an agent | agent_name |
| `interrupt_agent(agent_name)` | Interrupt running agent | agent_name |
| `read_system_logs(...)` | Read system logs | offset, limit, message_contains, level |
| `start_adw(...)` | Start AI Developer Workflow | name_of_adw, workflow_type, prompt, description |
| `check_adw(adw_id, ...)` | Check ADW status | adw_id, tail_count, event_type, include_step_details |

---

## Known Issues & Solutions

### Issue: AI Hallucinations in Tool Output

**Symptom:** The orchestrator reports incorrect values (e.g., wrong cost, wrong model) that don't match what the frontend displays.

**Root Cause:** The AI may interpret or "summarize" tool results instead of reading them literally.

**Solution:** Always trust the frontend display over AI-generated text. The frontend reads directly from:
1. Database via API (`/api/orchestrator`)
2. WebSocket events (`orchestrator_updated`)

**Example:**
- AI claimed: "$0.052" cost, "Opus" model
- Frontend showed: "$0.0022" cost (correct)
- Database had: `total_cost: 0.0022` (ground truth)

### Issue: Cost Shows $0.00

**Symptom:** Frontend header shows "Cost: $0.00" despite messages being sent.

**Root Cause:** `toFixed(2)` rounds small values (< $0.01) to zero.

**Solution:** Smart cost formatter (implemented in `useHeaderBar.ts`):
```typescript
const formatCost = (cost: number): string => {
  if (cost < 0.01) return cost.toFixed(4);      // $0.0012
  else if (cost < 1) return cost.toFixed(3);    // $0.123
  else return cost.toFixed(2);                   // $1.23
};
```

### Issue: Context Shows 0/200k

**Symptom:** Context window shows 0 tokens despite conversation history.

**Root Cause:** Token counts not being extracted from streaming events.

**Solution:** Extract from `message_delta` events in `orchestrator_service.py`:
```python
elif subtype == "message_delta":
    usage = data.get("usage", {})
    if usage:
        output_tokens = usage.get("output_tokens", 0)
        # Store for later cost calculation
```

### Issue: Model Mismatch

**Symptom:** AI claims to use a different model than configured.

**Verification:** Check `backend/modules/config.py`:
```python
DEFAULT_MODEL = "claude-haiku-4-5-20251001"  # Actual model
```

Also check `direct_api_transport.py` default:
```python
model: str = "claude-haiku-4-5-20251001"
```

---

## Cost Calculation Reference

### Model Pricing (per 1M tokens)
| Model | Input | Output |
|-------|-------|--------|
| Haiku | $0.25 | $1.25 |
| Sonnet | $3.00 | $15.00 |
| Opus | $15.00 | $75.00 |

### Cost Verification Formula
```python
# For Haiku (default model)
input_cost = input_tokens * 0.25 / 1_000_000
output_cost = output_tokens * 1.25 / 1_000_000
total_cost = input_cost + output_cost

# Example: 6129 input, 542 output
# (6129 * 0.25 + 542 * 1.25) / 1_000_000 = $0.0022
```

---

## Data Flow Verification

### Frontend → Backend → Database

```
1. User sends message
   ↓
2. Frontend POSTs to /api/chat
   ↓
3. Backend's orchestrator_service.py processes:
   - Sends to Anthropic API via DirectAPITransport
   - Receives streaming events
   - Extracts text from content_block_delta
   - Extracts usage from message_delta
   - Broadcasts chat_stream via WebSocket
   - Updates database with tokens/cost
   - Broadcasts orchestrator_updated via WebSocket
   ↓
4. Frontend receives WebSocket events:
   - chat_stream → displays response text
   - orchestrator_updated → updates cost/token display
```

### WebSocket Event Types
| Event | Purpose | Key Fields |
|-------|---------|------------|
| `heartbeat` | Keep-alive | timestamp |
| `chat_stream` | Response chunks | chunk, is_complete |
| `orchestrator_updated` | Cost/token updates | orchestrator.total_cost, input_tokens, output_tokens |
| `agent_created` | New subagent | agent.id, agent.name |
| `agent_log` | Agent activity | log.content, log.type |
| `agent_updated` | Status change | agent.status |

---

## Verification Checklist

### After Making Changes
- [ ] Backend logs show no errors
- [ ] Frontend connects (WebSocket "Connected" status)
- [ ] Sending a message produces streaming response
- [ ] Cost updates in header after response
- [ ] Context shows non-zero token count
- [ ] Database values match frontend display

### Database Queries for Debugging
```sql
-- Check orchestrator state
SELECT * FROM orchestrator_agents WHERE archived = false;

-- Check recent chat messages
SELECT * FROM orchestrator_chats ORDER BY created_at DESC LIMIT 10;

-- Check system logs
SELECT * FROM system_logs ORDER BY timestamp DESC LIMIT 20;

-- Check agents
SELECT * FROM agents WHERE archived = false;
```

---

## File Locations Reference

| Component | Path |
|-----------|------|
| Backend Config | `backend/modules/config.py` |
| DirectAPITransport | `backend/modules/direct_api_transport.py` |
| Orchestrator Service | `backend/modules/orchestrator_service.py` |
| Agent Manager | `backend/modules/agent_manager.py` |
| Database Functions | `backend/modules/database.py` |
| Frontend Store | `frontend/src/stores/orchestratorStore.ts` |
| Header Bar Logic | `frontend/src/composables/useHeaderBar.ts` |
| Cost Display Component | `frontend/src/components/OrchestratorChat.vue` |
| SDK Message Parser (WSL) | `~/.local/lib/python3.12/site-packages/claude_agent_sdk/_internal/message_parser.py` |
