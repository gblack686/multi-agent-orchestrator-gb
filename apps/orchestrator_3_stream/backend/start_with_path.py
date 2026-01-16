#!/usr/bin/env python3
"""Start the orchestrator backend with updated PATH for claude CLI."""
import os
import sys
import subprocess

# Prepend ~/.local/bin to PATH for updated claude CLI
home = os.path.expanduser("~")
local_bin = os.path.join(home, ".local", "bin")
current_path = os.environ.get("PATH", "")
os.environ["PATH"] = f"{local_bin}:{current_path}"

# Get the directory of this script
script_dir = os.path.dirname(os.path.abspath(__file__))
main_py = os.path.join(script_dir, "main.py")

# Load environment from .env file
from dotenv import load_dotenv
load_dotenv(os.path.join(script_dir, "..", ".env"))

# Run main.py as a subprocess so __name__ == "__main__" triggers
os.chdir(script_dir)
os.execv(sys.executable, [sys.executable, main_py])
