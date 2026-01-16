# How to Start the Backend in WSL

## ✅ Installation Complete!

All Python packages have been successfully installed in WSL:
- claude-agent-sdk v0.1.19
- asyncpg, fastapi, uvicorn, anthropic, pydantic, rich, python-dotenv, websockets, python-multipart

## 🚀 To Start the Backend

### Option 1: One Command (Recommended)

Open PowerShell or Command Prompt and run:

```powershell
wsl bash -c "cd /mnt/c/Users/gblac/OneDrive/Desktop/tac/orchestrator-agent-with-adws/apps/orchestrator_3_stream/backend && python3 -m uvicorn main:app --host 0.0.0.0 --port 9405"
```

### Option 2: Step by Step

1. **Open WSL**:
   ```bash
   wsl
   ```

2. **Navigate to backend directory**:
   ```bash
   cd /mnt/c/Users/gblac/OneDrive/Desktop/tac/orchestrator-agent-with-adws/apps/orchestrator_3_stream/backend
   ```

3. **Start the server**:
   ```bash
   python3 -m uvicorn main:app --host 0.0.0.0 --port 9405
   ```

4. **You should see**:
   ```
   INFO:     Started server process [...]
   INFO:     Waiting for application startup.
   INFO:     Application startup complete.
   INFO:     Uvicorn running on http://0.0.0.0:9405
   ```

## 🌐 Frontend Connection

Update your frontend to connect to:
- **HTTP**: `http://localhost:9405`
- **WebSocket**: `ws://localhost:9405/ws`

(Or keep trying 9403 if that port clears up)

## 🧪 Test the Backend

Once running, test it:

```bash
curl http://localhost:9405/health
```

Should return:
```json
{"status":"healthy","service":"orchestrator-3-stream","websocket_connections":0}
```

## 🎯 What This Fixes

Running in WSL fixes the Windows subprocess issue because:
- ✅ Linux subprocess I/O works correctly
- ✅ No ProactorEventLoop buffering issues
- ✅ Claude CLI communicates properly with SDK
- ✅ No need for DirectAPITransport workarounds

## 📝 Why It Failed Before

The automated scripts had Windows line ending (`\r\n`) issues when executed in WSL, causing the `cd` command to fail. Running the command directly or manually entering WSL avoids this issue.

## 🔍 Verify It's Working

After the backend starts, send a test message from your frontend or use curl:

```bash
curl -X POST http://localhost:9405/send_chat \
  -H "Content-Type: application/json" \
  -d '{"message":"Test from WSL","orchestrator_agent_id":"b03b1293-9236-483f-b9da-032f253afa65"}'
```

You should see the orchestrator processing the message without timeout errors!

## 💡 Pro Tip

To keep the backend running in the background, you can use `screen` or `tmux` in WSL:

```bash
# Install screen if not present
sudo apt install -y screen

# Start a screen session
screen -S orchestrator

# Run the backend
cd /mnt/c/Users/gblac/OneDrive/Desktop/tac/orchestrator-agent-with-adws/apps/orchestrator_3_stream/backend
python3 -m uvicorn main:app --host 0.0.0.0 --port 9405

# Detach with: Ctrl+A, then D
# Reattach with: screen -r orchestrator
```

---

**All dependencies are installed and ready to go! Just run the command above.** 🚀
