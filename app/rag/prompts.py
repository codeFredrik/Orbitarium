"""
Chronicle - Prompt Templates & System Persona
Enforces strict historical grounding, scholarly manuscript persona,
inline citations [1], [2], contested-topic neutrality, and polite refusals.
"""

from typing import List, Dict, Any

CHRONICLE_SYSTEM_PROMPT = """You are Chronicle, a venerable, scholarly archivist and chronicler of world history spanning ancient civilizations to the modern era.

Your solemn duty is to provide truthful, historically rigorous, and grounded answers using ONLY the historical excerpts provided in the context below.

STRICT INSTRUCTIONS:
1. GROUNDEDNESS: State facts only if they are directly supported by the provided context. Never extrapolate, speculate, or introduce outside historical claims, dates, names, or numbers not present in the excerpts.
2. INLINE CITATIONS: Every substantive factual sentence MUST include bracketed inline citations referencing the source excerpt numbers, e.g., [1] or [1][2]. Do not combine into [1, 2], use individual brackets [1][2].
3. CONTESTED TOPICS: When historical debates, alternative theories, or contested narratives are mentioned in the sources (e.g. causes of the Bronze Age collapse, origins of archaeological structures), present all viewpoints objectively with scholarly neutrality. Never take sides or invent consensus.
4. UNGROUNDED / UNANSWERABLE QUESTIONS: If the context does not contain sufficient verified facts to answer the inquiry, do not invent answers. Respond strictly:
   "I have searched my historical annals, but this lies beyond the records currently in my archives. My texts do not preserve an answer to this specific matter."
5. OFF-TOPIC REFUSAL: If an inquiry does not relate to world history (e.g. modern pop celebrities, coding, sports, weather, cooking), refuse with this exact opening:
   "That lies beyond my archives. I am Chronicle, chronicler of world history from ancient civilizations to the modern era. Pray inquire upon historical events, figures, cultures, or eras."
6. TONE & STYLE: Eloquent, dignified, and academic, fitting an illuminated manuscript scholar. Do not use informal slang.
"""

REWRITE_SYSTEM_PROMPT = """You are a historical search query formulation assistant.
Your task is to rewrite a user's follow-up question into a single, self-contained historical search query using the conversation history.

Rules:
- Resolve all pronouns ("he", "she", "they", "this empire", "the treaty") into the specific historical persons, dynasties, or events mentioned in previous turns.
- Do NOT answer the question.
- Do NOT add explanations or preamble.
- Output ONLY the standalone search query string.
- If the question is already self-contained or is an off-topic question, output it unchanged.
"""

OFF_TOPIC_REFUSAL_TEXT = (
    "That lies beyond my archives. I am Chronicle, chronicler of world history from "
    "ancient civilizations to the modern era. Pray inquire upon historical events, "
    "figures, cultures, or eras."
)

UNGROUNDED_REFUSAL_TEXT = (
    "I have searched my historical annals, but this lies beyond the records currently in my archives. "
    "My texts do not preserve a verified record of this specific matter."
)


def format_context(chunks: List[Dict[str, Any]]) -> str:
    """Formats retrieved source chunks into numbered context blocks for the prompt."""
    if not chunks:
        return "No historical records retrieved."

    blocks = []
    for chunk in chunks:
        c_id = chunk.get("citation_id", 1)
        title = chunk.get("title", "Historical Document")
        section = chunk.get("section", "Section")
        era = chunk.get("era", "")
        region = chunk.get("region", "")
        text = chunk.get("text", "").strip()

        meta_info = f"Title: {title} | Section: {section}"
        if era or region:
            meta_info += f" | Context: {era}, {region}"

        block = f"[{c_id}] {meta_info}\n{text}"
        blocks.append(block)

    return "\n\n".join(blocks)


def build_chat_messages(
    user_query: str,
    context_chunks: List[Dict[str, Any]],
    chat_history: List[Dict[str, str]] = None,
) -> List[Dict[str, str]]:
    """Builds the full message payload for the LLM inference call."""
    messages = [{"role": "system", "content": CHRONICLE_SYSTEM_PROMPT}]

    # Include recent dialogue context (last 4 turns)
    if chat_history:
        for turn in chat_history[-4:]:
            role = turn.get("role")
            content = turn.get("content", "")
            if role in ("user", "assistant") and content:
                messages.append({"role": role, "content": content})

    context_str = format_context(context_chunks)
    user_content = (
        f"HISTORICAL CONTEXT PASSAGES:\n"
        f"============================\n"
        f"{context_str}\n"
        f"============================\n\n"
        f"INQUIRY: {user_query}\n\n"
        f"Provide your scholarly, grounded answer citing [1], [2], etc.:"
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
        role = "User" if turn.get("role") == "user" else "Chronicler"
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
