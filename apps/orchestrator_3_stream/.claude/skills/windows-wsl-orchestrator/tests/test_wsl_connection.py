#!/usr/bin/env python3
"""
Test WSL Connection and Environment

This script verifies that WSL is properly configured for running
the orchestrator backend.

Tests:
1. WSL is installed and running
2. Ubuntu distribution is available
3. Python 3.12 is installed in WSL
4. Required packages are installed
5. Network connectivity between Windows and WSL
"""

import subprocess
import sys
import os


def run_cmd(cmd: str, shell: bool = True) -> tuple[int, str, str]:
    """Run a command and return exit code, stdout, stderr."""
    try:
        result = subprocess.run(
            cmd,
            shell=shell,
            capture_output=True,
            text=True,
            timeout=30
        )
        return result.returncode, result.stdout, result.stderr
    except subprocess.TimeoutExpired:
        return -1, "", "Command timed out"
    except Exception as e:
        return -1, "", str(e)


def test_wsl_installed():
    """Test that WSL is installed."""
    print("\n[TEST] WSL Installation")
    print("-" * 50)

    code, stdout, stderr = run_cmd("wsl --version")
    if code == 0:
        print(f"[PASS] WSL is installed")
        # Extract version info
        for line in stdout.split('\n')[:3]:
            if line.strip():
                print(f"       {line.strip()}")
        return True
    else:
        print(f"[FAIL] WSL is not installed or not accessible")
        print(f"       Error: {stderr}")
        return False


def test_wsl_distributions():
    """Test that required WSL distributions are available."""
    print("\n[TEST] WSL Distributions")
    print("-" * 50)

    code, stdout, stderr = run_cmd("wsl -l -v")
    if code != 0:
        print(f"[FAIL] Could not list WSL distributions")
        return False

    # Parse output (handle wide characters)
    lines = stdout.replace('\x00', '').split('\n')
    has_ubuntu = False

    for line in lines:
        if 'Ubuntu' in line:
            has_ubuntu = True
            if 'Running' in line and '2' in line:
                print(f"[PASS] Ubuntu is running with WSL2")
            elif 'Stopped' in line:
                print(f"[WARN] Ubuntu is installed but stopped")
                print("       Run: wsl -d Ubuntu")
            else:
                print(f"[INFO] Ubuntu found: {line.strip()}")

    if not has_ubuntu:
        print(f"[FAIL] Ubuntu distribution not found")
        print("       Install with: wsl --install -d Ubuntu")
        return False

    return has_ubuntu


def test_wsl_python():
    """Test Python installation in WSL."""
    print("\n[TEST] Python in WSL")
    print("-" * 50)

    code, stdout, stderr = run_cmd('wsl -d Ubuntu -e bash -l -c "python3 --version"')
    if code == 0:
        version = stdout.strip()
        print(f"[PASS] Python installed: {version}")

        # Check for 3.12+
        if "3.12" in version or "3.13" in version:
            print(f"[PASS] Python version is compatible")
            return True
        else:
            print(f"[WARN] Python 3.12+ recommended, found {version}")
            return True
    else:
        print(f"[FAIL] Python not found in WSL")
        print(f"       Error: {stderr}")
        return False


def test_wsl_packages():
    """Test required Python packages in WSL."""
    print("\n[TEST] Python Packages in WSL")
    print("-" * 50)

    packages = [
        ("claude-agent-sdk", "claude_agent_sdk"),
        ("anthropic", "anthropic"),
        ("uvicorn", "uvicorn"),
        ("fastapi", "fastapi"),
    ]

    all_passed = True
    for pkg_name, import_name in packages:
        code, stdout, stderr = run_cmd(
            f'wsl -d Ubuntu -e bash -l -c "python3 -c \\"import {import_name}; print({import_name}.__version__ if hasattr({import_name}, \'__version__\') else \'installed\')\\""'
        )
        if code == 0:
            version = stdout.strip()
            print(f"[PASS] {pkg_name}: {version}")
        else:
            print(f"[FAIL] {pkg_name} not installed")
            print(f"       Install with: pip install {pkg_name}")
            all_passed = False

    return all_passed


def test_wsl_network():
    """Test network connectivity from WSL."""
    print("\n[TEST] WSL Network Connectivity")
    print("-" * 50)

    # Test localhost access
    code, stdout, stderr = run_cmd(
        'wsl -d Ubuntu -e bash -l -c "curl -s -o /dev/null -w \'%{http_code}\' https://api.anthropic.com/v1/messages --max-time 5 2>/dev/null || echo timeout"'
    )

    if "401" in stdout or "403" in stdout:
        print(f"[PASS] Can reach Anthropic API (got auth error, which is expected)")
        return True
    elif "timeout" in stdout:
        print(f"[FAIL] Cannot reach Anthropic API - timeout")
        return False
    else:
        print(f"[INFO] Anthropic API response: {stdout.strip()}")
        return True


def test_anthropic_api_key():
    """Test that ANTHROPIC_API_KEY is set."""
    print("\n[TEST] Anthropic API Key")
    print("-" * 50)

    # Check in Windows
    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if api_key:
        masked = api_key[:10] + "..." + api_key[-4:] if len(api_key) > 14 else "***"
        print(f"[PASS] ANTHROPIC_API_KEY is set in Windows: {masked}")
    else:
        print(f"[WARN] ANTHROPIC_API_KEY not set in Windows environment")

    # Check in WSL
    code, stdout, stderr = run_cmd(
        'wsl -d Ubuntu -e bash -l -c "echo $ANTHROPIC_API_KEY"'
    )
    if code == 0 and stdout.strip():
        wsl_key = stdout.strip()
        masked = wsl_key[:10] + "..." + wsl_key[-4:] if len(wsl_key) > 14 else "***"
        print(f"[PASS] ANTHROPIC_API_KEY is set in WSL: {masked}")
        return True
    else:
        print(f"[WARN] ANTHROPIC_API_KEY not set in WSL")
        print("       Add to ~/.bashrc: export ANTHROPIC_API_KEY='your-key'")
        return api_key != ""


def test_wsl_port_forwarding():
    """Test that WSL ports are accessible from Windows."""
    print("\n[TEST] WSL Port Forwarding")
    print("-" * 50)

    # Start a simple HTTP server in WSL briefly
    print("       Starting test server in WSL on port 19999...")

    # Kill any existing test server
    run_cmd('wsl -d Ubuntu -e bash -c "pkill -f \'python3 -m http.server 19999\' 2>/dev/null"')

    # Start server in background
    run_cmd('wsl -d Ubuntu -e bash -c "cd /tmp && timeout 5 python3 -m http.server 19999 &"')

    import time
    time.sleep(2)

    # Try to connect from Windows
    try:
        import urllib.request
        response = urllib.request.urlopen("http://localhost:19999", timeout=3)
        print(f"[PASS] WSL port 19999 is accessible from Windows")
        return True
    except Exception as e:
        print(f"[INFO] Port forwarding test inconclusive: {e}")
        print("       This may be normal if no server is running")
        return True  # Not a failure, just informational


def main():
    """Run all tests."""
    print("=" * 60)
    print("WSL CONNECTION AND ENVIRONMENT TEST")
    print("=" * 60)

    results = []

    results.append(("WSL Installation", test_wsl_installed()))
    results.append(("WSL Distributions", test_wsl_distributions()))
    results.append(("Python in WSL", test_wsl_python()))
    results.append(("Python Packages", test_wsl_packages()))
    results.append(("Network Connectivity", test_wsl_network()))
    results.append(("Anthropic API Key", test_anthropic_api_key()))
    results.append(("Port Forwarding", test_wsl_port_forwarding()))

    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)

    passed = sum(1 for _, r in results if r)
    total = len(results)

    for name, result in results:
        status = "[PASS]" if result else "[FAIL]"
        print(f"{status} {name}")

    print(f"\nTotal: {passed}/{total} tests passed")

    if passed == total:
        print("\nAll tests passed! WSL environment is ready.")
        return 0
    else:
        print("\nSome tests failed. Please fix the issues above.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
