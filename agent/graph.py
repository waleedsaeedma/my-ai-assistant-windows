"""The agent: LangGraph loop of  think -> (use a tool) -> think -> answer.

Tools (Phase 4: Desktop Commander files/commands) are passed in by the caller.
Every tool call goes through ApprovalMiddleware (safety/approvals.py).
"""

from __future__ import annotations

from dataclasses import dataclass

from langchain.agents import create_agent
from langchain.agents.middleware import (
    ModelCallLimitMiddleware,
    SummarizationMiddleware,
    dynamic_prompt,
)
from langgraph.checkpoint.memory import InMemorySaver

from agent.brain import SmartFallback, build_models, load_settings
from agent.prompts import build_system_prompt
from safety.approvals import ApprovalMiddleware

MAX_MODEL_CALLS_PER_MESSAGE = 25   # stops endless tool loops (browsing needs more steps)


def _tool_name(tool) -> str:
    return getattr(tool, "name", None) or (tool.get("name") if isinstance(tool, dict) else str(tool))


@dynamic_prompt
def fresh_instructions(request) -> str:
    """Rebuild the instructions before every call: current time + real tool list."""
    tools = [_tool_name(t) for t in (request.tools or [])]
    return build_system_prompt(tool_names=tools)


@dataclass
class Assistant:
    agent: object              # the compiled LangGraph agent
    switch: SmartFallback      # tells which model answered last
    main_model: str
    backup_model: str


def build_assistant(tools: list | None = None, checkpointer=None, settings: dict | None = None) -> Assistant:
    settings = settings or load_settings()
    main, backup = build_models(settings)
    switch = SmartFallback(backup)

    agent = create_agent(
        model=main,
        tools=tools or [],
        middleware=[
            fresh_instructions,                     # 1. up-to-date instructions
            switch,                                 # 2. main model, or backup if busy
            ApprovalMiddleware(),                   # 3. guards + your approval for every tool call
            ModelCallLimitMiddleware(run_limit=MAX_MODEL_CALLS_PER_MESSAGE),
            SummarizationMiddleware(                # 4. long chats: summarise old parts
                model=backup,
                trigger=("tokens", 60_000),
                keep=("messages", 20),
            ),
        ],
        checkpointer=checkpointer or InMemorySaver(),   # remembers the chat (in memory for now)
        name="my_ai_assistant",
    )
    return Assistant(agent, switch, settings["model"]["name"], settings["model"]["fallback"])
