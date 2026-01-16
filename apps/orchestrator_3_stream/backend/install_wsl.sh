#!/bin/bash
set -e

echo "=== Installing Python packages in WSL ==="
cd /mnt/c/Users/gblac/OneDrive/Desktop/tac/orchestrator-agent-with-adws/apps/orchestrator_3_stream/backend

echo "Installing packages..."
pip3 install --user --upgrade pip
pip3 install --user fastapi uvicorn[standard] websockets python-multipart asyncpg claude-agent-sdk rich pydantic python-dotenv anthropic

echo ""
echo "=== Installation complete ==="
echo "Installed packages:"
pip3 list --user | grep -E "fastapi|uvicorn|claude"

echo ""
echo "=== Ready to run backend ==="
echo "Command: python3 -m uvicorn main:app --host 0.0.0.0 --port 9403"
