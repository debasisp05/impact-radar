"""Drives the datahub-enrich skill as a real Claude Agent SDK run.

This is the one place in the backend that hands control to an LLM agent. It is
invoked only by writeback_service.write_back, which is itself only called on the
user's explicit confirmation (see the plan's "Where the confirmation gate
sits"). The agent's own report is NOT trusted for success — write_back
independently re-queries the entity and diffs it. This module's only job is to
run the agent to completion (or fail loudly) and return its transcript for
audit logging.
"""

import asyncio
import logging
from typing import Callable

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ResultMessage,
    TextBlock,
    ToolResultBlock,
    ToolUseBlock,
    UserMessage,
    query,
)

from impact_engine.config import Settings
from impact_engine.datahub_client import datahub_mcp_server_spec
from impact_engine.writeback_service.skill_prompt import SYSTEM_PROMPT, build_task_prompt

logger = logging.getLogger(__name__)

# The MCP server name the agent sees; tool permission ids are
# mcp__<server>__<tool>. Kept in sync with mcp_servers key below.
_MCP_SERVER_NAME = "datahub"

# Exactly the tools this agent may use — the write-back row of
# docs/specs/00-datahub-tool-mapping.md, nothing else. Listing them in
# allowed_tools auto-approves them (no interactive permission prompt), which is
# also the only reliable path: routing approval through a can_use_tool callback
# instead was live-verified to fail here with "Tool permission request failed:
# Stream closed" on every call, so it is deliberately NOT used.
#
# save_document is included as the agent's second write-back mechanism
# (skill_prompt.py step 2); note it creates a new entity rather than mutating
# the target URN, so write_back's own independent verification (service.py)
# checks for it via DataHubClient.search_documents on a separate connection,
# not via the before/after get_entities diff used for update_description.
_ALLOWED_TOOLS = [
    f"mcp__{_MCP_SERVER_NAME}__get_entities",
    f"mcp__{_MCP_SERVER_NAME}__list_schema_fields",
    f"mcp__{_MCP_SERVER_NAME}__update_description",
    f"mcp__{_MCP_SERVER_NAME}__add_tags",
    f"mcp__{_MCP_SERVER_NAME}__add_structured_properties",
    f"mcp__{_MCP_SERVER_NAME}__save_document",
]

# Built-in tools explicitly blocked so a confused agent can't shell out or touch
# the filesystem — it has no legitimate use for these during write-back. Denying
# (not prompting) keeps an off-task call from stalling a non-interactive run.
_DISALLOWED_TOOLS = ["Bash", "Read", "Write", "Edit", "WebFetch", "WebSearch", "Glob", "Grep"]

# Bounds so a confused agent can't hang the write-back request forever, but
# generous enough for the skill's full mandatory workflow: append the source
# description note, save the analysis document (related to the source and
# any downstream targets in one call — no per-downstream tool call needed),
# then re-read to verify — each tool call is a turn, so this runs to well
# under a dozen in practice. Write-back is outside the 10s analysis-path
# budget, so the latency is fine.
_MAX_TURNS = 24
_TIMEOUT_SECONDS = 240.0


class WriteBackAgentError(RuntimeError):
    """Raised when the agent run fails, errors, or times out. write_back
    catches this and turns it into WriteBackResult(success=False, ...)."""


def _short_tool_name(name: str) -> str:
    """`mcp__datahub__update_description` -> `update_description`, for
    concise execution-log lines. Falls back to the raw name for anything
    that doesn't match the expected mcp__<server>__<tool> shape."""
    prefix = f"mcp__{_MCP_SERVER_NAME}__"
    return name[len(prefix) :] if name.startswith(prefix) else name


async def run_enrich_agent(
    urn: str,
    note: str,
    report_title: str,
    report_content: str,
    downstream_urns: list[str],
    settings: Settings,
    on_event: Callable[[str], None] | None = None,
) -> str:
    """Run the datahub-enrich agent to persist `note` (via update_description)
    and the analysis report (via save_document) onto `urn` — the analysis
    document is also related (save_document's related_assets) to each URN in
    `downstream_urns`, so those assets carry visible blast-radius context too.
    Returns the agent's final text transcript (for audit logging). Raises
    WriteBackAgentError on failure/timeout. Does NOT determine write-back
    success — write_back verifies all of it independently, via get_entities
    and search_documents.

    If given, `on_event` is called live, once per turn/tool-call/tool-result
    as the agent streams messages back — the one place in the backend where
    the frontend's real-time execution-log pane gets to show genuine agentic
    activity (tool calls, not just a spinner) rather than a post-hoc summary.
    """
    options = ClaudeAgentOptions(
        system_prompt=SYSTEM_PROMPT,
        mcp_servers={_MCP_SERVER_NAME: datahub_mcp_server_spec(settings)},
        allowed_tools=_ALLOWED_TOOLS,
        disallowed_tools=_DISALLOWED_TOOLS,
        max_turns=_MAX_TURNS,
        # Minimal, self-contained: don't inherit host Claude Code settings so
        # behavior doesn't depend on what's installed/configured on the box.
        setting_sources=None,
    )

    transcript: list[str] = []
    result: ResultMessage | None = None

    async def _drive() -> None:
        nonlocal result
        prompt = build_task_prompt(urn, note, report_title, report_content, downstream_urns)
        async for message in query(prompt=prompt, options=options):
            if isinstance(message, AssistantMessage):
                for block in message.content:
                    if isinstance(block, TextBlock):
                        transcript.append(block.text)
                        if on_event and block.text.strip():
                            on_event(f"Agent: {block.text.strip()}")
                    elif isinstance(block, ToolUseBlock) and on_event:
                        on_event(f"Agent → calling {_short_tool_name(block.name)}")
            elif isinstance(message, UserMessage) and on_event:
                # Tool results come back as a UserMessage, not on the
                # AssistantMessage that issued the ToolUseBlock.
                blocks = message.content if isinstance(message.content, list) else []
                for block in blocks:
                    if isinstance(block, ToolResultBlock):
                        status = "error" if block.is_error else "ok"
                        on_event(f"Agent ← tool result ({status})")
            elif isinstance(message, ResultMessage):
                result = message

    try:
        await asyncio.wait_for(_drive(), timeout=_TIMEOUT_SECONDS)
    except asyncio.TimeoutError as exc:
        raise WriteBackAgentError(
            f"datahub-enrich agent timed out after {_TIMEOUT_SECONDS:.0f}s"
        ) from exc
    except Exception as exc:  # noqa: BLE001 - re-raised as our own error type
        raise WriteBackAgentError(f"datahub-enrich agent run failed: {exc}") from exc

    if result is None:
        raise WriteBackAgentError("datahub-enrich agent produced no result message")
    if result.is_error:
        detail = "; ".join(result.errors) if result.errors else (result.result or "unknown error")
        raise WriteBackAgentError(f"datahub-enrich agent reported an error: {detail}")

    final_text = "\n".join(transcript).strip()
    logger.info("datahub-enrich agent finished in %d turn(s): %s", result.num_turns, final_text)
    if on_event:
        on_event(f"Agent finished in {result.num_turns} turn(s)")
    return final_text
