#!/bin/bash
# Start orchestrator backend in WSL with updated claude PATH

export PATH="$HOME/.local/bin:$PATH"
cd /mnt/c/Users/gblac/OneDrive/Desktop/tac/orchestrator-agent-with-adws/apps/orchestrator_3_stream

# Load environment from .env file
set -a
source .env
set +a

cd backend
python3 main.py
