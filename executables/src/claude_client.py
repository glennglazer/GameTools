"""Anthropic Claude API client with tool-use loop.

Sends conversation to Claude, executes tool calls locally against the
SQLite databases, and continues until Claude stops with a text response.
"""
import json
from pathlib import Path
from typing import Any

import anthropic

import tools as _tools

# RAG docs loaded at startup — provide game rules context in the system prompt
_RAG_DIRS: list[Path] = []
_SYSTEM_PROMPT: str = ""

# Keywords that indicate a query is off-context for the selected game
_CONTEXT_ALERTS: dict[str, list[str]] = {
    # TES contexts
    "Morrowind": ["smithing", "creation club", "hearthfire", "sigil stone"],
    "Oblivion":  ["smithing", "hearthfire", "creation club"],
    "Skyrim":    [],
    # DA contexts
    "Origins":     ["inquisition", "veilguard", "da2", "dragon age ii"],
    "Awakening":   ["inquisition", "veilguard", "da2", "dragon age ii"],
    "DA2":         ["inquisition", "veilguard", "origins", "awakening"],
    "Inquisition": ["veilguard", "da2", "origins", "awakening"],
    "Veilguard":   ["inquisition", "da2", "origins", "awakening"],
}


def set_rag_dirs(rag_dirs: list[Path]) -> None:
    """Load RAG markdown docs from all directories and build the system prompt."""
    import logging
    log = logging.getLogger(__name__)

    global _RAG_DIRS, _SYSTEM_PROMPT
    _RAG_DIRS = list(rag_dirs)

    docs = []
    for rag_dir in rag_dirs:
        md_files = sorted(rag_dir.glob("*.md"))
        log.debug("set_rag_dirs: loading %d docs from %s", len(md_files), rag_dir)
        for md_file in md_files:
            log.debug("set_rag_dirs: reading %s", md_file.name)
            docs.append(f"## {md_file.stem}\n\n{md_file.read_text(encoding='utf-8')}")

    log.debug("set_rag_dirs: system prompt built with %d docs total", len(docs))

    _SYSTEM_PROMPT = (
        "You are GameTools Assistant, an expert on crafting systems across multiple game franchises. "
        "You cover:\n"
        "  • The Elder Scrolls (TES): Morrowind, Oblivion, Skyrim — alchemy, enchanting, smithing, homestead\n"
        "  • Dragon Age (DA): Origins, Awakening, DA2, Inquisition, The Veilguard — herbalism, "
        "poison-making, trap-making, runecrafting, crafting schematics, enchanting, Caretaker system\n\n"
        "You have access to a SQLite database via tools. "
        "Use tools to answer questions precisely — never invent numbers.\n\n"
        "Rules and mechanics for each game are provided below.\n\n"
        + "\n\n---\n\n".join(docs)
    )


def _context_check(user_message: str, game_context: str) -> str | None:
    """Return a warning string if the query seems off for the current game context, else None."""
    if not game_context or game_context in ("All TES", "All DA"):
        return None
    alerts = _CONTEXT_ALERTS.get(game_context, [])
    lower = user_message.lower()
    triggered = [kw for kw in alerts if kw in lower]
    if triggered:
        return (
            f"⚠️ **Context mismatch**: Your current game context is **{game_context}**, "
            f"but your query mentions {', '.join(repr(k) for k in triggered)}, "
            f"which {'is' if len(triggered) == 1 else 'are'} not typical for {game_context}. "
            f"Did you mean to change the game context?"
        )
    return None


def chat(
    messages: list[dict],
    api_key: str,
    game_context: str = "",
    model: str = "claude-sonnet-5",
    max_tool_rounds: int = 15,
) -> dict:
    """Run a full tool-use conversation loop.

    Returns
    -------
    dict with keys:
        "response"    → final assistant text
        "tool_calls"  → list of {name, arguments, result} for each tool used
        "warning"     → context mismatch warning string or None
        "error"       → error string or None
    """
    client = anthropic.Anthropic(api_key=api_key)

    system = _SYSTEM_PROMPT
    if game_context and game_context not in ("All TES", "All DA"):
        system += (
            f"\n\n## Active Game Context\n\nThe user is currently focused on **{game_context}**. "
            f"Unless the question explicitly mentions another game, assume all queries refer to {game_context}."
        )

    warning: str | None = None
    if messages:
        last_user = next(
            (m["content"] for m in reversed(messages) if m["role"] == "user"), ""
        )
        if isinstance(last_user, str):
            warning = _context_check(last_user, game_context)

    tool_calls_log: list[dict] = []
    conv = list(messages)

    for _round in range(max_tool_rounds):
        try:
            response = client.messages.create(
                model=model,
                max_tokens=8192,
                system=system,
                tools=_tools.TOOLS,
                messages=conv,
            )
        except anthropic.AuthenticationError:
            return {
                "response": "",
                "tool_calls": tool_calls_log,
                "warning": warning,
                "error": "Invalid API key. Please update your credentials in Settings.",
            }
        except anthropic.APIError as exc:
            return {
                "response": "",
                "tool_calls": tool_calls_log,
                "warning": warning,
                "error": f"API error: {exc}",
            }

        if response.stop_reason == "end_turn":
            text = "".join(
                block.text for block in response.content
                if hasattr(block, "text")
            )
            return {
                "response": text,
                "tool_calls": tool_calls_log,
                "warning": warning,
                "error": None,
            }

        if response.stop_reason == "tool_use":
            conv.append({
                "role": "assistant",
                "content": [block.model_dump() for block in response.content],
            })

            tool_results = []
            for block in response.content:
                if block.type != "tool_use":
                    continue
                tool_name = block.name
                arguments = block.input if isinstance(block.input, dict) else {}
                result = _tools.call_tool(tool_name, arguments)
                tool_calls_log.append({
                    "name": tool_name,
                    "arguments": arguments,
                    "result": result,
                })
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": json.dumps(result, default=str),
                })

            conv.append({"role": "user", "content": tool_results})
            continue

        text = "".join(
            block.text for block in response.content if hasattr(block, "text")
        )
        return {
            "response": text or f"(Stopped: {response.stop_reason})",
            "tool_calls": tool_calls_log,
            "warning": warning,
            "error": None,
        }

    return {
        "response": "",
        "tool_calls": tool_calls_log,
        "warning": warning,
        "error": f"Reached maximum tool-use rounds ({max_tool_rounds}) without a final answer.",
    }
