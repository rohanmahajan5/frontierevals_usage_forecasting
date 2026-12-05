"""Helpers for scripted policies: where an agent is in its conversation."""


def last_user_text(messages):
    return next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")


def turns_since_user(messages):
    """Assistant turns since the last user message (0 = first reply to it)."""
    n = 0
    for m in reversed(messages):
        if m["role"] == "user":
            return n
        n += m["role"] == "assistant"
    return n


def turns_since(messages, prefix):
    """Assistant turns since the last user message starting with `prefix`."""
    n = 0
    for m in reversed(messages):
        if m["role"] == "user" and m["content"].startswith(prefix):
            return n
        n += m["role"] == "assistant"
    return n


def is_subagent(agent):
    from ..subagent import AGENT_PREFIX

    return agent.startswith(AGENT_PREFIX)


def unit_of(agent):
    return agent.split(":", 1)[1].split("#", 1)[0]
