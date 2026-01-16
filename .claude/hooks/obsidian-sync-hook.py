#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = [
#     "pyyaml",
#     "python-dotenv",
# ]
# ///

"""
Obsidian Sync Post-Tool-Use Hook

This hook detects file changes in the .claude directory and syncs them to an
Obsidian vault. It transforms Python hooks, markdown commands, agents, and
skills into Obsidian-compatible format with YAML frontmatter and MTG theming.

The hook is triggered on PostToolUse events and checks if the modified file
is within the .claude directory structure (hooks, commands, agents, skills).
If so, it applies the appropriate transformer and syncs to Obsidian.

Environment Variables:
    HOOK_DISABLE_OBSIDIAN_SYNC: Set to '1' to disable this hook entirely
    OBSIDIAN_SYNC_DRY_RUN: Override dry_run setting ('1' or '0')
    OBSIDIAN_SYNC_PATHS: Override default sync paths (JSON list)
    OBSIDIAN_VAULT_PATH: Path to the Obsidian vault

Configuration via .claude/settings.json:
    obsidianSync:
        enabled: true/false
        claudeDir: ".claude"
        obsidianPath: "/path/to/vault"
        dryRun: true/false
        syncPriority: ["hooks", "commands", "agents", "skills"]
"""

import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# Import local utilities - handle import errors gracefully
try:
    from utils.obsidian_sync import (
        ObsidianSyncManager,
        HookTransformer,
        CommandTransformer,
        AgentTransformer,
        SkillTransformer,
        compute_content_hash,
        get_iso8601_timestamp,
    )
    from utils.scryfall_client import ScryfallClient
    IMPORTS_AVAILABLE = True
except ImportError:
    IMPORTS_AVAILABLE = False


# Default configuration values
DEFAULT_CONFIG = {
    "enabled": True,
    "claudeDir": ".claude",
    "obsidianPath": os.environ.get("OBSIDIAN_VAULT_PATH", ""),
    "dryRun": True,
    "syncPriority": ["hooks", "commands", "agents", "skills"],
    "cachePath": ".cache/scryfall",
}

# File type patterns for .claude subdirectories
FILE_TYPE_PATTERNS = {
    "hooks": (".py",),
    "commands": (".md",),
    "agents": (".md",),
    "skills": ("SKILL.md",),
}


def load_settings() -> dict[str, Any]:
    """
    Load obsidianSync configuration from .claude/settings.json.

    Returns:
        dict: Configuration dictionary with obsidianSync settings
    """
    settings_path = Path.cwd() / ".claude" / "settings.json"
    config = DEFAULT_CONFIG.copy()

    if settings_path.exists():
        try:
            with open(settings_path, "r", encoding="utf-8") as f:
                settings = json.load(f)
                obsidian_config = settings.get("obsidianSync", {})
                config.update(obsidian_config)
        except (json.JSONDecodeError, IOError):
            pass

    # Environment variable overrides
    if os.environ.get("OBSIDIAN_SYNC_DRY_RUN"):
        config["dryRun"] = os.environ.get("OBSIDIAN_SYNC_DRY_RUN") == "1"

    if os.environ.get("OBSIDIAN_SYNC_PATHS"):
        try:
            config["syncPriority"] = json.loads(os.environ.get("OBSIDIAN_SYNC_PATHS", "[]"))
        except json.JSONDecodeError:
            pass

    if os.environ.get("OBSIDIAN_VAULT_PATH"):
        config["obsidianPath"] = os.environ.get("OBSIDIAN_VAULT_PATH")

    return config


def is_claude_file(file_path: str, claude_dir: str, sync_priority: list[str]) -> tuple[bool, str]:
    """
    Check if a file path is within the .claude directory and should be synced.

    Args:
        file_path: The file path to check
        claude_dir: The .claude directory name
        sync_priority: List of subdirectories to sync

    Returns:
        tuple: (is_claude_file, file_type) where file_type is the subdirectory name
    """
    if not file_path:
        return False, ""

    path = Path(file_path)
    path_str = str(path)

    # Check if the path contains the .claude directory
    if claude_dir not in path_str:
        return False, ""

    # Determine which subdirectory this file belongs to
    for subdir in sync_priority:
        subdir_pattern = f"{claude_dir}/{subdir}"
        if subdir_pattern in path_str or f"{claude_dir}\\{subdir}" in path_str:
            # Verify file extension matches expected type
            extensions = FILE_TYPE_PATTERNS.get(subdir, ())
            if subdir == "skills":
                # Skills are identified by SKILL.md filename
                if path.name == "SKILL.md":
                    return True, subdir
            elif any(path_str.endswith(ext) for ext in extensions):
                # Skip utility modules and __init__.py for hooks
                if subdir == "hooks" and (path.name.startswith("__") or "/utils/" in path_str):
                    return False, ""
                return True, subdir

    return False, ""


def get_transformer_for_type(file_type: str):
    """
    Get the appropriate transformer class for a file type.

    Args:
        file_type: One of 'hooks', 'commands', 'agents', 'skills'

    Returns:
        Transformer class or None
    """
    transformer_map = {
        "hooks": HookTransformer,
        "commands": CommandTransformer,
        "agents": AgentTransformer,
        "skills": SkillTransformer,
    }
    return transformer_map.get(file_type)


def sync_single_file(
    source_path: Path,
    file_type: str,
    config: dict[str, Any],
    scryfall_client: Optional[Any] = None,
) -> dict[str, Any]:
    """
    Sync a single file to Obsidian vault.

    Args:
        source_path: Path to the source file
        file_type: Type of file (hooks, commands, agents, skills)
        config: Configuration dictionary
        scryfall_client: Optional ScryfallClient for MTG theming

    Returns:
        dict: Sync result with status and details
    """
    start_time = time.time()

    result = {
        "source": str(source_path),
        "type": file_type,
        "timestamp": get_iso8601_timestamp(),
        "status": "pending",
        "destination": "",
        "content_hash": "",
        "file_size": 0,
        "processing_time_ms": 0,
        "error": None,
        "dry_run": config.get("dryRun", True),
        "mtg_lookup": None,
    }

    try:
        # Verify source file exists
        if not source_path.exists():
            result["status"] = "skipped"
            result["error"] = "Source file does not exist"
            return result

        # Get file size
        result["file_size"] = source_path.stat().st_size

        # Get transformer class
        transformer_class = get_transformer_for_type(file_type)
        if not transformer_class:
            result["status"] = "error"
            result["error"] = f"No transformer for type: {file_type}"
            return result

        # Initialize transformer and transform content
        transformer = transformer_class(source_path)
        transformed_content = transformer.transform()

        # Compute content hash for change detection
        content_hash = compute_content_hash(transformed_content)
        result["content_hash"] = content_hash

        # Compute destination path
        claude_dir = Path(config.get("claudeDir", ".claude"))
        obsidian_vault = Path(config.get("obsidianPath", ""))

        if not obsidian_vault or not str(obsidian_vault):
            result["status"] = "skipped"
            result["error"] = "No Obsidian vault path configured"
            return result

        # Determine destination based on file type
        relative = source_path.relative_to(Path.cwd() / claude_dir)
        if file_type == "hooks":
            dest_name = source_path.stem + ".md"
            dest_path = obsidian_vault / "claude-code" / "hooks" / dest_name
        elif file_type == "skills":
            skill_name = source_path.parent.name
            dest_path = obsidian_vault / "claude-code" / "skills" / skill_name / "_index.md"
        else:
            dest_path = obsidian_vault / "claude-code" / relative

        result["destination"] = str(dest_path)

        # Optional MTG lookup for hook theming
        if scryfall_client and file_type == "hooks":
            try:
                metadata = transformer.extract_metadata()
                category = metadata.get("category", "general")
                card = scryfall_client.get_card_for_category(category)
                result["mtg_lookup"] = {
                    "category": category,
                    "card_name": card.get("name"),
                    "color": card.get("color"),
                }
            except Exception:
                pass

        # Handle dry run mode
        if config.get("dryRun", True):
            result["status"] = "dry_run"
            result["would_write_bytes"] = len(transformed_content.encode("utf-8"))
        else:
            # Check if content has changed
            if dest_path.exists():
                existing_content = dest_path.read_text(encoding="utf-8")
                existing_hash = compute_content_hash(existing_content)

                if existing_hash == content_hash:
                    result["status"] = "unchanged"
                    result["processing_time_ms"] = int((time.time() - start_time) * 1000)
                    return result

            # Ensure destination directory exists
            dest_path.parent.mkdir(parents=True, exist_ok=True)

            # Write transformed content
            dest_path.write_text(transformed_content, encoding="utf-8")
            result["status"] = "synced"
            result["bytes_written"] = len(transformed_content.encode("utf-8"))

    except Exception as e:
        result["status"] = "error"
        result["error"] = str(e)

    result["processing_time_ms"] = int((time.time() - start_time) * 1000)
    return result


def write_sync_log(result: dict[str, Any], session_id: str) -> None:
    """
    Write sync result to the obsidian-sync.json log file.

    Args:
        result: Sync result dictionary
        session_id: Claude session ID
    """
    log_dir = Path.cwd() / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "obsidian-sync.json"

    log_entry = {
        "timestamp": get_iso8601_timestamp(),
        "session_id": session_id,
        **result,
    }

    try:
        existing_logs = []
        if log_file.exists():
            try:
                with open(log_file, "r", encoding="utf-8") as f:
                    existing_logs = json.load(f)
                    if not isinstance(existing_logs, list):
                        existing_logs = [existing_logs]
            except (json.JSONDecodeError, ValueError):
                existing_logs = []

        existing_logs.append(log_entry)

        # Keep only last 500 entries
        if len(existing_logs) > 500:
            existing_logs = existing_logs[-500:]

        with open(log_file, "w", encoding="utf-8") as f:
            json.dump(existing_logs, f, indent=2, ensure_ascii=False)

    except IOError:
        pass


def main():
    """
    Main entry point for the Obsidian sync hook.

    Reads PostToolUse event from stdin, checks if the file is in .claude,
    and syncs to Obsidian if applicable.
    """
    # Check if hook is disabled
    if os.environ.get("HOOK_DISABLE_OBSIDIAN_SYNC") == "1":
        sys.exit(0)

    # Check if imports are available
    if not IMPORTS_AVAILABLE:
        sys.exit(0)

    try:
        # Read JSON input from stdin
        input_data = json.load(sys.stdin)

        # Extract relevant fields from PostToolUse event
        session_id = input_data.get("session_id", "unknown")
        tool_name = input_data.get("tool_name", "")
        tool_input = input_data.get("tool_input", {})

        # Get file path from tool input (Write or Edit tools)
        file_path = tool_input.get("file_path", "")

        # Skip if no file path or not a file-modifying tool
        if not file_path or tool_name not in ("Write", "Edit"):
            sys.exit(0)

        # Load configuration
        config = load_settings()

        # Check if sync is enabled
        if not config.get("enabled", True):
            sys.exit(0)

        # Check if file is in .claude directory
        claude_dir = config.get("claudeDir", ".claude")
        sync_priority = config.get("syncPriority", ["hooks", "commands", "agents", "skills"])
        is_claude, file_type = is_claude_file(file_path, claude_dir, sync_priority)

        if not is_claude:
            sys.exit(0)

        # Initialize ScryFall client for MTG theming
        scryfall_client = None
        try:
            cache_path = Path.cwd() / config.get("cachePath", ".cache/scryfall")
            scryfall_client = ScryfallClient(cache_path)
        except Exception:
            pass

        # Sync the file
        source_path = Path(file_path)
        result = sync_single_file(source_path, file_type, config, scryfall_client)

        # Write to log
        write_sync_log(result, session_id)

        # Always exit 0 to not block tool execution
        sys.exit(0)

    except json.JSONDecodeError:
        sys.exit(0)
    except Exception:
        sys.exit(0)


if __name__ == "__main__":
    main()
