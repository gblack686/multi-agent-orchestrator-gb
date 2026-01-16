#!/bin/bash
set -e

cd /mnt/c/Users/gblac/OneDrive/Desktop/tac/orchestrator-agent-with-adws/apps/orchestrator_3_stream/backend

echo "==================================="
echo "Starting Orchestrator Backend in WSL"
echo "==================================="
echo ""
echo "Working directory: $(pwd)"
echo "Python version: $(python3 --version)"
echo ""
echo "Checking required packages..."
python3 -c "import fastapi, uvicorn, asyncpg, claude_agent_sdk; print('✅ All required packages imported successfully')"
echo ""
echo "Starting uvicorn server on 0.0.0.0:9403..."
echo "Frontend should connect to: http://localhost:9403"
echo "WebSocket should connect to: ws://localhost:9403/ws"
echo ""

python3 -m uvicorn main:app --host 0.0.0.0 --port 9403
