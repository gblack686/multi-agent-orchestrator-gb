#!/usr/bin/env python3
"""
Log Viewer Startup Script

This script starts the Log Viewer FastAPI application.
Run this from WSL or use uvicorn directly.

Usage:
    python3 start.py

Or with uvicorn directly:
    python3 -m uvicorn main:app --host 0.0.0.0 --port 5998 --reload
"""

import os
import sys
import subprocess


def main():
    # Change to the log_viewer directory
    script_dir = os.path.dirname(os.path.abspath(__file__))
    os.chdir(script_dir)

    print("=" * 60)
    print("LOG VIEWER - Orchestrator Log Browser")
    print("=" * 60)
    print(f"Working directory: {script_dir}")
    print(f"Starting server on http://0.0.0.0:5998")
    print("=" * 60)

    # Check for .env file in parent backend directory
    backend_env = os.path.join(script_dir, "..", "backend", ".env")
    if os.path.exists(backend_env):
        print(f"Using .env from: {backend_env}")
    else:
        print(f"Warning: No .env file found at {backend_env}")
        print("Make sure DATABASE_URL is set in your environment")

    print()
    print("Press Ctrl+C to stop the server")
    print("=" * 60)
    print()

    # Start uvicorn
    try:
        subprocess.run([
            sys.executable, "-m", "uvicorn",
            "main:app",
            "--host", "0.0.0.0",
            "--port", "5998",
            "--reload"
        ], check=True)
    except KeyboardInterrupt:
        print("\nServer stopped")
    except subprocess.CalledProcessError as e:
        print(f"Server failed with exit code {e.returncode}")
        sys.exit(1)


if __name__ == "__main__":
    main()
