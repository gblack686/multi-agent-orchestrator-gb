#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = [
#     "pyyaml",
# ]
# ///

"""
Obsidian Sync Module

This module handles transforming .claude files to Obsidian-compatible markdown format.
It provides transformer classes for hooks, commands, agents, and skills, along with
an orchestrating sync manager that handles the entire sync process.

Features:
- HookTransformer: Parses Python hooks and extracts metadata for Obsidian frontmatter
- CommandTransformer: Enhances existing markdown commands with sync metadata
- AgentTransformer: Enhances existing markdown agents with sync metadata
- SkillTransformer: Restructures skill content for Obsidian _index.md format
- ObsidianSyncManager: Orchestrates syncing with dry_run mode and JSON logging
"""

import ast
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import yaml


def get_iso8601_timestamp() -> str:
    """
    Generate an ISO8601 timestamp with Z suffix for UTC.

    Returns:
        str: ISO8601 formatted timestamp (e.g., '2024-01-15T10:30:00Z')
    """
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def compute_content_hash(content: str) -> str:
    """
    Compute a SHA256 hash of content for change detection.

    Args:
        content: The content string to hash

    Returns:
        str: Hexadecimal hash string (first 12 characters)
    """
    return hashlib.sha256(content.encode("utf-8")).hexdigest()[:12]


def format_yaml_frontmatter(metadata: dict[str, Any]) -> str:
    """
    Format metadata as YAML frontmatter with proper delimiters.

    Args:
        metadata: Dictionary of metadata fields

    Returns:
        str: YAML frontmatter string with --- delimiters
    """
    # Use yaml.dump with specific settings for clean output
    yaml_content = yaml.dump(
        metadata,
        default_flow_style=False,
        allow_unicode=True,
        sort_keys=False,
        width=1000,  # Prevent line wrapping
    )
    return f"---\n{yaml_content}---\n"


def extract_existing_frontmatter(content: str) -> tuple[dict[str, Any], str]:
    """
    Extract YAML frontmatter from markdown content.

    Args:
        content: Markdown content potentially containing frontmatter

    Returns:
        tuple: (frontmatter_dict, remaining_content)
    """
    frontmatter_pattern = r"^---\s*\n(.*?)\n---\s*\n"
    match = re.match(frontmatter_pattern, content, re.DOTALL)

    if match:
        try:
            frontmatter = yaml.safe_load(match.group(1)) or {}
            remaining = content[match.end():]
            return frontmatter, remaining
        except yaml.YAMLError:
            return {}, content

    return {}, content


class HookTransformer:
    """
    Transforms Python hook files into Obsidian-compatible markdown.

    This transformer parses Python hook scripts, extracts metadata including
    function names, docstrings, dependencies, and event types, then generates
    markdown documentation with comprehensive YAML frontmatter.

    Attributes:
        EVENT_TYPE_MAPPING: Maps hook filename patterns to event types
        CATEGORY_MAPPING: Maps event types to functional categories
        MTG_COLOR_MAPPING: Maps categories to Magic: The Gathering colors
    """

    EVENT_TYPE_MAPPING = {
        "pre_tool_use": "PreToolUse",
        "post_tool_use": "PostToolUse",
        "pre_compact": "PreCompact",
        "session_start": "SessionStart",
        "notification": "Notification",
        "stop": "Stop",
        "subagent_stop": "SubagentStop",
        "user_prompt_submit": "UserPromptSubmit",
        "send_event": "SendEvent",
    }

    CATEGORY_MAPPING = {
        "PreToolUse": "validation",
        "PostToolUse": "logging",
        "PreCompact": "context",
        "SessionStart": "lifecycle",
        "Notification": "notification",
        "Stop": "lifecycle",
        "SubagentStop": "lifecycle",
        "UserPromptSubmit": "input",
        "SendEvent": "integration",
    }

    MTG_COLOR_MAPPING = {
        "validation": "white",
        "logging": "blue",
        "context": "black",
        "lifecycle": "green",
        "notification": "red",
        "input": "colorless",
        "integration": "gold",
    }

    def __init__(self, source_path: Path):
        """
        Initialize the hook transformer.

        Args:
            source_path: Path to the Python hook file
        """
        self.source_path = source_path
        self.content = ""
        self.ast_tree: Optional[ast.Module] = None
        self._parsed = False

    def _parse_source(self) -> None:
        """Parse the Python source file and build AST."""
        if self._parsed:
            return

        self.content = self.source_path.read_text(encoding="utf-8")
        try:
            self.ast_tree = ast.parse(self.content)
            self._parsed = True
        except SyntaxError:
            self.ast_tree = None
            self._parsed = True

    def extract_metadata(self) -> dict[str, Any]:
        """
        Extract comprehensive metadata from the hook file.

        Returns:
            dict: Metadata including name, purpose, event_type, dependencies, category
        """
        self._parse_source()

        filename = self.source_path.stem
        event_type = self._determine_event_type(filename)
        category = self.CATEGORY_MAPPING.get(event_type, "general")

        metadata = {
            "name": self._format_hook_name(filename),
            "purpose": self._extract_module_docstring(),
            "event_type": event_type,
            "dependencies": self._extract_dependencies(),
            "category": category,
            "functions": self._extract_function_names(),
            "has_main": self._has_main_function(),
            "python_version": self._extract_python_version(),
        }

        return metadata

    def _determine_event_type(self, filename: str) -> str:
        """
        Determine the event type based on filename.

        Args:
            filename: Hook filename without extension

        Returns:
            str: Event type name
        """
        # Direct mapping lookup
        if filename in self.EVENT_TYPE_MAPPING:
            return self.EVENT_TYPE_MAPPING[filename]

        # Pattern matching for variants
        for pattern, event_type in self.EVENT_TYPE_MAPPING.items():
            if pattern in filename.lower():
                return event_type

        return "Unknown"

    def _format_hook_name(self, filename: str) -> str:
        """
        Format hook name for display.

        Args:
            filename: Hook filename without extension

        Returns:
            str: Formatted hook name with hyphens
        """
        return filename.replace("_", "-") + "-hook"

    def _extract_module_docstring(self) -> str:
        """
        Extract the module-level docstring.

        Returns:
            str: Module docstring or default description
        """
        if not self.ast_tree:
            return "Python hook for Claude Code"

        docstring = ast.get_docstring(self.ast_tree)
        if docstring:
            # Return first line for brief purpose
            first_line = docstring.strip().split("\n")[0]
            return first_line

        return "Python hook for Claude Code"

    def _extract_dependencies(self) -> list[str]:
        """
        Extract dependencies from inline script metadata.

        Returns:
            list: List of dependency package names
        """
        # Parse PEP 723 inline script metadata
        deps_pattern = r'#\s*dependencies\s*=\s*\[(.*?)\]'
        match = re.search(deps_pattern, self.content, re.DOTALL)

        if match:
            deps_str = match.group(1)
            # Extract quoted strings
            deps = re.findall(r'"([^"]+)"', deps_str)
            return deps

        return []

    def _extract_function_names(self) -> list[str]:
        """
        Extract all function names defined in the module.

        Returns:
            list: List of function names
        """
        if not self.ast_tree:
            return []

        functions = []
        for node in ast.walk(self.ast_tree):
            if isinstance(node, ast.FunctionDef):
                functions.append(node.name)

        return functions

    def _has_main_function(self) -> bool:
        """
        Check if the module has a main function.

        Returns:
            bool: True if main function exists
        """
        if not self.ast_tree:
            return False

        for node in ast.walk(self.ast_tree):
            if isinstance(node, ast.FunctionDef) and node.name == "main":
                return True

        return False

    def _extract_python_version(self) -> str:
        """
        Extract required Python version from script metadata.

        Returns:
            str: Python version requirement or default
        """
        pattern = r'#\s*requires-python\s*=\s*"([^"]+)"'
        match = re.search(pattern, self.content)

        if match:
            return match.group(1)

        return ">=3.8"

    def transform(self) -> str:
        """
        Transform the hook file into Obsidian markdown.

        Returns:
            str: Complete markdown document with frontmatter and content
        """
        metadata = self.extract_metadata()
        category = metadata["category"]
        mtg_color = self.MTG_COLOR_MAPPING.get(category, "colorless")

        # Build comprehensive frontmatter
        frontmatter = {
            "type": "hook",
            "name": metadata["name"],
            "status": "active",
            "category": category,
            "tags": ["claude-code", "hook", metadata["event_type"].lower(), category],
            "cssclasses": ["hook-documentation"],
            "synced_from": str(self.source_path),
            "synced_date": get_iso8601_timestamp(),
            "event": metadata["event_type"],
            "matcher": "*",
            "language": "python",
            "dependencies": metadata["dependencies"],
            "mtg_card": f"{metadata['name']}-card",
            "mtg_color": mtg_color,
            "banner": f"hooks/{category}-banner.png",
            "card_uri": f"obsidian://open?vault=claude&file=hooks/{metadata['name']}",
        }

        # Build markdown body
        body_parts = [
            f"# {metadata['name'].replace('-', ' ').title()}",
            "",
            f"> {metadata['purpose']}",
            "",
            "## Overview",
            "",
            f"**Event Type:** `{metadata['event_type']}`",
            f"**Category:** {category.title()}",
            f"**Python Version:** `{metadata['python_version']}`",
            "",
        ]

        # Add dependencies section if present
        if metadata["dependencies"]:
            body_parts.extend([
                "## Dependencies",
                "",
            ])
            for dep in metadata["dependencies"]:
                body_parts.append(f"- `{dep}`")
            body_parts.append("")

        # Add functions section
        if metadata["functions"]:
            body_parts.extend([
                "## Functions",
                "",
            ])
            for func in metadata["functions"]:
                body_parts.append(f"- `{func}()`")
            body_parts.append("")

        # Add source code section
        body_parts.extend([
            "## Source Code",
            "",
            "```python",
            self.content.strip(),
            "```",
            "",
        ])

        # Combine frontmatter and body
        return format_yaml_frontmatter(frontmatter) + "\n".join(body_parts)


class CommandTransformer:
    """
    Transforms command markdown files with Obsidian sync metadata.

    This transformer enhances existing command markdown files by adding
    or updating YAML frontmatter with sync-related metadata while
    preserving the original content structure.

    Attributes:
        source_path: Path to the command markdown file
    """

    def __init__(self, source_path: Path):
        """
        Initialize the command transformer.

        Args:
            source_path: Path to the command markdown file
        """
        self.source_path = source_path
        self.content = ""
        self._loaded = False

    def _load_content(self) -> None:
        """Load the markdown content from the source file."""
        if self._loaded:
            return

        self.content = self.source_path.read_text(encoding="utf-8")
        self._loaded = True

    def extract_metadata(self) -> dict[str, Any]:
        """
        Extract metadata from the command file.

        Returns:
            dict: Metadata including name, description, and argument hints
        """
        self._load_content()

        existing_frontmatter, _ = extract_existing_frontmatter(self.content)

        metadata = {
            "name": self.source_path.stem,
            "description": existing_frontmatter.get("description", ""),
            "argument_hint": existing_frontmatter.get("argument-hint", ""),
            "has_frontmatter": bool(existing_frontmatter),
        }

        # Extract title from first heading if no description
        if not metadata["description"]:
            title_match = re.search(r"^#\s+(.+)$", self.content, re.MULTILINE)
            if title_match:
                metadata["description"] = title_match.group(1)

        return metadata

    def transform(self) -> str:
        """
        Transform the command file with Obsidian sync metadata.

        Returns:
            str: Enhanced markdown with updated frontmatter
        """
        self._load_content()

        metadata = self.extract_metadata()
        existing_frontmatter, body = extract_existing_frontmatter(self.content)

        # Build enhanced frontmatter
        enhanced_frontmatter = {
            "type": "command",
            "name": metadata["name"],
            "status": "active",
            "category": self._determine_category(metadata["name"]),
            "tags": ["claude-code", "command", "slash-command"],
            "cssclasses": ["command-documentation"],
            "synced_from": str(self.source_path),
            "synced_date": get_iso8601_timestamp(),
        }

        # Preserve original frontmatter fields
        if existing_frontmatter:
            for key, value in existing_frontmatter.items():
                if key not in enhanced_frontmatter:
                    enhanced_frontmatter[key] = value

        # Add description if available
        if metadata["description"]:
            enhanced_frontmatter["description"] = metadata["description"]

        if metadata["argument_hint"]:
            enhanced_frontmatter["argument-hint"] = metadata["argument_hint"]

        return format_yaml_frontmatter(enhanced_frontmatter) + body

    def _determine_category(self, name: str) -> str:
        """
        Determine command category based on name patterns.

        Args:
            name: Command name

        Returns:
            str: Category name
        """
        category_patterns = {
            "plan": "planning",
            "build": "development",
            "review": "quality",
            "fix": "maintenance",
            "prime": "initialization",
            "question": "inquiry",
            "orch": "orchestration",
            "expert": "expertise",
            "load": "resources",
            "start": "lifecycle",
        }

        name_lower = name.lower()
        for pattern, category in category_patterns.items():
            if pattern in name_lower:
                return category

        return "general"


class AgentTransformer:
    """
    Transforms agent markdown files with Obsidian sync metadata.

    This transformer enhances existing agent markdown files by adding
    or updating YAML frontmatter with sync-related metadata while
    preserving the original agent configuration and content.

    Attributes:
        source_path: Path to the agent markdown file
    """

    def __init__(self, source_path: Path):
        """
        Initialize the agent transformer.

        Args:
            source_path: Path to the agent markdown file
        """
        self.source_path = source_path
        self.content = ""
        self._loaded = False

    def _load_content(self) -> None:
        """Load the markdown content from the source file."""
        if self._loaded:
            return

        self.content = self.source_path.read_text(encoding="utf-8")
        self._loaded = True

    def extract_metadata(self) -> dict[str, Any]:
        """
        Extract metadata from the agent file.

        Returns:
            dict: Metadata including name, description, tools, model, and color
        """
        self._load_content()

        existing_frontmatter, _ = extract_existing_frontmatter(self.content)

        metadata = {
            "name": existing_frontmatter.get("name", self.source_path.stem),
            "description": existing_frontmatter.get("description", ""),
            "tools": existing_frontmatter.get("tools", ""),
            "model": existing_frontmatter.get("model", ""),
            "color": existing_frontmatter.get("color", ""),
            "has_frontmatter": bool(existing_frontmatter),
        }

        return metadata

    def transform(self) -> str:
        """
        Transform the agent file with Obsidian sync metadata.

        Returns:
            str: Enhanced markdown with updated frontmatter
        """
        self._load_content()

        metadata = self.extract_metadata()
        existing_frontmatter, body = extract_existing_frontmatter(self.content)

        # Build enhanced frontmatter
        enhanced_frontmatter = {
            "type": "agent",
            "name": metadata["name"],
            "status": "active",
            "category": "subagent",
            "tags": ["claude-code", "agent", "subagent"],
            "cssclasses": ["agent-documentation"],
            "synced_from": str(self.source_path),
            "synced_date": get_iso8601_timestamp(),
        }

        # Preserve and enhance original frontmatter fields
        if existing_frontmatter:
            for key, value in existing_frontmatter.items():
                if key not in enhanced_frontmatter:
                    enhanced_frontmatter[key] = value

        # Ensure critical agent fields are present
        if metadata["description"]:
            enhanced_frontmatter["description"] = metadata["description"]
        if metadata["tools"]:
            enhanced_frontmatter["tools"] = metadata["tools"]
        if metadata["model"]:
            enhanced_frontmatter["model"] = metadata["model"]
        if metadata["color"]:
            enhanced_frontmatter["color"] = metadata["color"]

        return format_yaml_frontmatter(enhanced_frontmatter) + body


class SkillTransformer:
    """
    Transforms skill directories into Obsidian _index.md format.

    This transformer restructures skill content for Obsidian's folder
    index format, combining SKILL.md content with metadata and
    generating appropriate navigation structure.

    Attributes:
        source_path: Path to the SKILL.md file
    """

    def __init__(self, source_path: Path):
        """
        Initialize the skill transformer.

        Args:
            source_path: Path to the SKILL.md file
        """
        self.source_path = source_path
        self.skill_dir = source_path.parent
        self.content = ""
        self._loaded = False

    def _load_content(self) -> None:
        """Load the SKILL.md content."""
        if self._loaded:
            return

        self.content = self.source_path.read_text(encoding="utf-8")
        self._loaded = True

    def extract_metadata(self) -> dict[str, Any]:
        """
        Extract metadata from the skill file and directory.

        Returns:
            dict: Metadata including name, description, and supporting files
        """
        self._load_content()

        existing_frontmatter, _ = extract_existing_frontmatter(self.content)

        # Find supporting files in skill directory
        supporting_files = []
        for path in self.skill_dir.rglob("*"):
            if path.is_file() and path.name != "SKILL.md":
                rel_path = path.relative_to(self.skill_dir)
                supporting_files.append(str(rel_path))

        metadata = {
            "name": existing_frontmatter.get("name", self.skill_dir.name),
            "description": existing_frontmatter.get("description", ""),
            "allowed_tools": existing_frontmatter.get("allowed-tools", ""),
            "supporting_files": supporting_files,
            "has_frontmatter": bool(existing_frontmatter),
        }

        return metadata

    def transform(self) -> str:
        """
        Transform the skill into Obsidian _index.md format.

        Returns:
            str: Complete _index.md content with frontmatter
        """
        self._load_content()

        metadata = self.extract_metadata()
        existing_frontmatter, body = extract_existing_frontmatter(self.content)

        # Build enhanced frontmatter for _index.md
        enhanced_frontmatter = {
            "type": "skill",
            "name": metadata["name"],
            "status": "active",
            "category": "skill",
            "tags": ["claude-code", "skill", "agent-skill"],
            "cssclasses": ["skill-documentation", "folder-index"],
            "synced_from": str(self.source_path),
            "synced_date": get_iso8601_timestamp(),
        }

        # Preserve original frontmatter
        if existing_frontmatter:
            for key, value in existing_frontmatter.items():
                if key not in enhanced_frontmatter:
                    enhanced_frontmatter[key] = value

        if metadata["description"]:
            enhanced_frontmatter["description"] = metadata["description"]
        if metadata["allowed_tools"]:
            enhanced_frontmatter["allowed-tools"] = metadata["allowed_tools"]

        # Build body with navigation section for supporting files
        body_parts = [body.strip()]

        if metadata["supporting_files"]:
            body_parts.extend([
                "",
                "---",
                "",
                "## Related Files",
                "",
            ])
            for file_path in sorted(metadata["supporting_files"]):
                file_name = Path(file_path).stem
                body_parts.append(f"- [[{file_path}|{file_name}]]")

        return format_yaml_frontmatter(enhanced_frontmatter) + "\n".join(body_parts) + "\n"


class ObsidianSyncManager:
    """
    Orchestrates syncing .claude files to Obsidian vault.

    This manager handles the complete sync workflow including:
    - Discovering source files in .claude directory
    - Applying appropriate transformers based on file type
    - Writing transformed content to Obsidian vault
    - Supporting dry_run mode for previewing changes
    - Logging all sync results to JSON

    Attributes:
        claude_dir: Path to .claude directory
        obsidian_vault: Path to Obsidian vault destination
        dry_run: Whether to simulate sync without writing files
        log_file: Path to JSON log file
    """

    def __init__(
        self,
        claude_dir: Path,
        obsidian_vault: Path,
        dry_run: bool = False,
        log_file: Optional[Path] = None,
    ):
        """
        Initialize the sync manager.

        Args:
            claude_dir: Path to .claude directory
            obsidian_vault: Path to Obsidian vault destination
            dry_run: If True, simulate sync without writing files
            log_file: Optional path to JSON log file
        """
        self.claude_dir = Path(claude_dir)
        self.obsidian_vault = Path(obsidian_vault)
        self.dry_run = dry_run
        self.log_file = log_file or (self.obsidian_vault / ".sync-log.json")

        self._sync_results: list[dict[str, Any]] = []
        self._start_time: Optional[str] = None

    def discover_hooks(self) -> list[Path]:
        """
        Discover all hook files in .claude/hooks directory.

        Returns:
            list: Paths to Python hook files
        """
        hooks_dir = self.claude_dir / "hooks"
        if not hooks_dir.exists():
            return []

        hooks = []
        for path in hooks_dir.glob("*.py"):
            # Skip __init__.py and utility modules
            if path.name.startswith("__"):
                continue
            hooks.append(path)

        return sorted(hooks)

    def discover_commands(self) -> list[Path]:
        """
        Discover all command files in .claude/commands directory.

        Returns:
            list: Paths to command markdown files
        """
        commands_dir = self.claude_dir / "commands"
        if not commands_dir.exists():
            return []

        return sorted(commands_dir.rglob("*.md"))

    def discover_agents(self) -> list[Path]:
        """
        Discover all agent files in .claude/agents directory.

        Returns:
            list: Paths to agent markdown files
        """
        agents_dir = self.claude_dir / "agents"
        if not agents_dir.exists():
            return []

        return sorted(agents_dir.glob("*.md"))

    def discover_skills(self) -> list[Path]:
        """
        Discover all skill files in .claude/skills directory.

        Returns:
            list: Paths to SKILL.md files
        """
        skills_dir = self.claude_dir / "skills"
        if not skills_dir.exists():
            return []

        return sorted(skills_dir.rglob("SKILL.md"))

    def _compute_destination_path(
        self, source_path: Path, file_type: str
    ) -> Path:
        """
        Compute the destination path in Obsidian vault.

        Args:
            source_path: Original source file path
            file_type: Type of file (hook, command, agent, skill)

        Returns:
            Path: Destination path in Obsidian vault
        """
        relative = source_path.relative_to(self.claude_dir)

        if file_type == "hook":
            # hooks/foo.py -> claude-code/hooks/foo.md
            dest_name = source_path.stem + ".md"
            return self.obsidian_vault / "claude-code" / "hooks" / dest_name

        elif file_type == "skill":
            # skills/foo/SKILL.md -> claude-code/skills/foo/_index.md
            skill_name = source_path.parent.name
            return self.obsidian_vault / "claude-code" / "skills" / skill_name / "_index.md"

        else:
            # Preserve relative structure for commands and agents
            return self.obsidian_vault / "claude-code" / relative

    def _sync_file(
        self,
        source_path: Path,
        transformer_class: type,
        file_type: str,
    ) -> dict[str, Any]:
        """
        Sync a single file using the appropriate transformer.

        Args:
            source_path: Path to source file
            transformer_class: Transformer class to use
            file_type: Type of file being synced

        Returns:
            dict: Sync result with status and details
        """
        result = {
            "source": str(source_path),
            "type": file_type,
            "timestamp": get_iso8601_timestamp(),
            "status": "pending",
            "destination": "",
            "content_hash": "",
            "error": None,
        }

        try:
            # Initialize transformer and transform content
            transformer = transformer_class(source_path)
            transformed_content = transformer.transform()

            # Compute destination and hash
            dest_path = self._compute_destination_path(source_path, file_type)
            content_hash = compute_content_hash(transformed_content)

            result["destination"] = str(dest_path)
            result["content_hash"] = content_hash

            if self.dry_run:
                result["status"] = "dry_run"
                result["would_write"] = len(transformed_content)
            else:
                # Ensure destination directory exists
                dest_path.parent.mkdir(parents=True, exist_ok=True)

                # Check if content has changed
                if dest_path.exists():
                    existing_content = dest_path.read_text(encoding="utf-8")
                    existing_hash = compute_content_hash(existing_content)

                    if existing_hash == content_hash:
                        result["status"] = "unchanged"
                        return result

                # Write transformed content
                dest_path.write_text(transformed_content, encoding="utf-8")
                result["status"] = "synced"
                result["bytes_written"] = len(transformed_content.encode("utf-8"))

        except Exception as e:
            result["status"] = "error"
            result["error"] = str(e)

        return result

    def sync_all(self) -> dict[str, Any]:
        """
        Sync all .claude files to Obsidian vault.

        Returns:
            dict: Complete sync report with results for all files
        """
        self._start_time = get_iso8601_timestamp()
        self._sync_results = []

        # Sync hooks
        for hook_path in self.discover_hooks():
            result = self._sync_file(hook_path, HookTransformer, "hook")
            self._sync_results.append(result)

        # Sync commands
        for command_path in self.discover_commands():
            result = self._sync_file(command_path, CommandTransformer, "command")
            self._sync_results.append(result)

        # Sync agents
        for agent_path in self.discover_agents():
            result = self._sync_file(agent_path, AgentTransformer, "agent")
            self._sync_results.append(result)

        # Sync skills
        for skill_path in self.discover_skills():
            result = self._sync_file(skill_path, SkillTransformer, "skill")
            self._sync_results.append(result)

        # Generate summary report
        report = self._generate_report()

        # Log results to JSON
        self._write_log(report)

        return report

    def _generate_report(self) -> dict[str, Any]:
        """
        Generate a summary report of sync results.

        Returns:
            dict: Summary report with counts and details
        """
        status_counts = {
            "synced": 0,
            "unchanged": 0,
            "dry_run": 0,
            "error": 0,
        }

        type_counts = {
            "hook": 0,
            "command": 0,
            "agent": 0,
            "skill": 0,
        }

        errors = []

        for result in self._sync_results:
            status = result["status"]
            file_type = result["type"]

            if status in status_counts:
                status_counts[status] += 1

            if file_type in type_counts:
                type_counts[file_type] += 1

            if result.get("error"):
                errors.append({
                    "source": result["source"],
                    "error": result["error"],
                })

        return {
            "sync_started": self._start_time,
            "sync_completed": get_iso8601_timestamp(),
            "dry_run": self.dry_run,
            "source_directory": str(self.claude_dir),
            "destination_vault": str(self.obsidian_vault),
            "summary": {
                "total_files": len(self._sync_results),
                "by_status": status_counts,
                "by_type": type_counts,
            },
            "errors": errors,
            "results": self._sync_results,
        }

    def _write_log(self, report: dict[str, Any]) -> None:
        """
        Write sync report to JSON log file.

        Args:
            report: Sync report to write
        """
        if self.dry_run:
            # In dry run mode, don't write log file
            return

        try:
            # Ensure log directory exists
            self.log_file.parent.mkdir(parents=True, exist_ok=True)

            # Read existing log entries
            existing_logs = []
            if self.log_file.exists():
                try:
                    existing_logs = json.loads(
                        self.log_file.read_text(encoding="utf-8")
                    )
                    if not isinstance(existing_logs, list):
                        existing_logs = [existing_logs]
                except (json.JSONDecodeError, ValueError):
                    existing_logs = []

            # Append new report
            existing_logs.append(report)

            # Keep only last 100 sync records
            if len(existing_logs) > 100:
                existing_logs = existing_logs[-100:]

            # Write updated log
            self.log_file.write_text(
                json.dumps(existing_logs, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )

        except Exception:
            # Logging failures should not break the sync
            pass

    def get_sync_status(self) -> dict[str, Any]:
        """
        Get status of the last sync operation.

        Returns:
            dict: Last sync report or empty status
        """
        if not self.log_file.exists():
            return {"status": "no_previous_sync"}

        try:
            logs = json.loads(self.log_file.read_text(encoding="utf-8"))
            if isinstance(logs, list) and logs:
                return logs[-1]
            return {"status": "no_previous_sync"}
        except (json.JSONDecodeError, ValueError):
            return {"status": "log_corrupted"}


def main():
    """
    Command-line interface for Obsidian sync.

    Usage:
        python obsidian_sync.py --claude-dir .claude --vault ~/Obsidian/vault
        python obsidian_sync.py --claude-dir .claude --vault ~/Obsidian/vault --dry-run
    """
    import argparse

    parser = argparse.ArgumentParser(
        description="Sync .claude files to Obsidian vault"
    )
    parser.add_argument(
        "--claude-dir",
        type=Path,
        default=Path(".claude"),
        help="Path to .claude directory",
    )
    parser.add_argument(
        "--vault",
        type=Path,
        required=True,
        help="Path to Obsidian vault",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simulate sync without writing files",
    )
    parser.add_argument(
        "--log-file",
        type=Path,
        help="Path to JSON log file",
    )

    args = parser.parse_args()

    manager = ObsidianSyncManager(
        claude_dir=args.claude_dir,
        obsidian_vault=args.vault,
        dry_run=args.dry_run,
        log_file=args.log_file,
    )

    report = manager.sync_all()

    # Print summary
    print(f"Obsidian Sync {'(DRY RUN) ' if args.dry_run else ''}Complete")
    print(f"  Source: {report['source_directory']}")
    print(f"  Destination: {report['destination_vault']}")
    print(f"  Total files: {report['summary']['total_files']}")
    print(f"  By status:")
    for status, count in report["summary"]["by_status"].items():
        if count > 0:
            print(f"    {status}: {count}")
    print(f"  By type:")
    for file_type, count in report["summary"]["by_type"].items():
        if count > 0:
            print(f"    {file_type}: {count}")

    if report["errors"]:
        print(f"  Errors: {len(report['errors'])}")
        for error in report["errors"]:
            print(f"    - {error['source']}: {error['error']}")


if __name__ == "__main__":
    main()
