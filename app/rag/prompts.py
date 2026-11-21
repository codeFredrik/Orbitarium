"""
Prompt templates and system persona backed by the active domain configuration.

Domain-specific prose (persona, refusals, prompt scaffolding, role labels) is
loaded from the YAML file selected by DOMAIN_FILE; this module only assembles
messages around it.
"""

from typing import Any, Dict, List

from app.domain import get_domain

_domain = get_domain()

SYSTEM_PROMPT = _domain.persona_prompt
REWRITE_SYSTEM_PROMPT = _domain.rewrite_prompt
OFF_TOPIC_REFUSAL_TEXT = _domain.refusal_off_topic
UNGROUNDED_REFUSAL_TEXT = _domain.refusal_ungrounded


def format_context(chunks: List[Dict[str, Any]]) -> str:
    """Formats retrieved source chunks into numbered context blocks for the prompt."""
    if not chunks:
        return _domain.context_empty_message

    blocks = []
    for chunk in chunks:
        c_id = chunk.get("citation_id", 1)
        title = chunk.get("title", _domain.document_fallback_label)
        section = chunk.get("section", "Section")
        text = chunk.get("text", "").strip()

        meta_info = f"Title: {title} | Section: {section}"

        # Render each configured facet value verbatim, preserving field order.
        facet_values = [chunk.get(f.metadata_field, "") for f in _domain.facets]
        if any(facet_values):
            meta_info += " | Context: " + ", ".join(str(v) for v in facet_values)

        block = f"[{c_id}] {meta_info}\n{text}"
        blocks.append(block)

    return "\n\n".join(blocks)


def build_chat_messages(
    user_query: str,
    context_chunks: List[Dict[str, Any]],
    chat_history: List[Dict[str, str]] = None,
) -> List[Dict[str, str]]:
    """Builds the full message payload for the LLM inference call."""
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    # Include recent dialogue context (last 4 turns)
    if chat_history:
        for turn in chat_history[-4:]:
            role = turn.get("role")
            content = turn.get("content", "")
            if role in ("user", "assistant") and content:
                messages.append({"role": role, "content": content})

    context_str = format_context(context_chunks)
    user_content = (
        f"{_domain.context_header}\n"
        f"============================\n"
        f"{context_str}\n"
        f"============================\n\n"
        f"INQUIRY: {user_query}\n\n"
        f"{_domain.context_answer_instruction}"
    )

    messages.append({"role": "user", "content": user_content})
    return messages


def build_rewrite_messages(
    latest_query: str,
    chat_history: List[Dict[str, str]],
) -> List[Dict[str, str]]:
    """Builds query rewrite prompt messages."""
    history_summary = []
    for turn in chat_history[-4:]:
        role = "User" if turn.get("role") == "user" else _domain.assistant_role_label
        history_summary.append(f"{role}: {turn.get('content', '')}")

    dialogue_str = "\n".join(history_summary)

    prompt = (
        f"CONVERSATION HISTORY:\n{dialogue_str}\n\n"
        f"LATEST FOLLOW-UP QUESTION:\n{latest_query}\n\n"
        f"STANDALONE SEARCH QUERY:"
    )

    return [
        {"role": "system", "content": REWRITE_SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ]
