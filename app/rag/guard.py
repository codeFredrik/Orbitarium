"""
Entity / designator guard for grounded answers.

The relevance gate scores a query against passages, but an invented mission name
that borrows a real entity ("Luna 47", "Kepler-99c") can still score highly.
This module extracts named designators from the user's question and checks that
each one actually appears in the final context chunks before generation.

Designators are a capitalized name immediately followed by a number (optionally
hyphenated and optionally ending in one lowercase letter), e.g.:

    "Sputnik 1", "Apollo 11", "Chandrayaan-3", "Kepler-99c", "Chang'e 6"

Bare numbers and years ("in 1969", "23 August") are ignored.
"""

import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from app.config import settings

# A capitalized word, then either a hyphenated number or a space-separated
# number, optionally ending in a single lowercase suffix letter (99c).
_DESIGNATOR_RE = re.compile(
    r"\b(?P<name>[A-Z][A-Za-z'\u2019]*)"
    r"(?:\s*[-\u2013\u2014]\s*|\s+)"
    r"(?P<number>\d+[a-z]?)\b"
)

# Capitalized sentence starters, question words, prepositions and months are
# never designator names. This keeps "In 1969" and "August 1969" from being
# treated as invented entities.
_NON_DESIGNATOR_WORDS = frozenset(
    {
        "a", "an", "the", "and", "but", "or", "of", "for", "to", "as", "at",
        "by", "in", "on", "off", "out", "up", "down", "over", "under", "from",
        "into", "onto", "with", "without", "about", "around", "between",
        "during", "since", "after", "before", "until", "while", "when",
        "where", "which", "who", "whom", "whose", "how", "why", "what",
        "what's", "is", "are", "was", "were", "be", "been", "being", "am",
        "do", "does", "did", "done", "can", "could", "would", "should",
        "will", "shall", "may", "might", "must", "has", "have", "had",
        "describe", "explain", "compare", "contrast", "list", "tell", "give",
        "name", "find", "show", "define", "summarize", "summarise", "discuss",
        "identify", "state", "cite", "write", "provide", "outline",
        "january", "february", "march", "april", "may", "june", "july",
        "august", "september", "october", "november", "december",
    }
)

_SEPARATOR_RE = re.compile(r"[-\u2013\u2014'\u2019]+")
_WHITESPACE_RE = re.compile(r"\s+")


def normalize(text: str) -> str:
    """Lowercase and fold hyphen, apostrophe and whitespace into one space."""
    lowered = (text or "").lower()
    folded = _SEPARATOR_RE.sub(" ", lowered)
    return _WHITESPACE_RE.sub(" ", folded).strip()


def extract_designators(query: str) -> List[str]:
    """
    Return the named designators in ``query`` in order of appearance.

    Bare numbers and years are ignored, as are sentence starters such as "In"
    or month names. Results are de-duplicated by their normalized form.
    """
    designators: List[str] = []
    seen = set()

    for match in _DESIGNATOR_RE.finditer(query or ""):
        name = match.group("name")
        key = name.lower()
        if key in _NON_DESIGNATOR_WORDS:
            continue
        # Skip possessives such as "NASA's 2024 budget".
        if key.endswith("'s") or key.endswith("\u2019s"):
            continue

        designator = match.group(0).strip()
        normalized = normalize(designator)
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        designators.append(designator)

    return designators


def designators_supported(
    query: str,
    chunks: Sequence[Dict[str, Any]],
    top_n: Optional[int] = None,
) -> Tuple[bool, List[str]]:
    """
    Check every designator in ``query`` against the final context chunks.

    A designator is supported when its normalized form appears, on word
    boundaries, in the normalized title or text of any of the first ``top_n``
    chunks (default: ``TOP_K_RERANK``). Returns ``(ok, missing_designators)``
    where ``missing_designators`` keeps the original spelling for logging.
    """
    designators = extract_designators(query)
    if not designators:
        return True, []

    limit = settings.TOP_K_RERANK if top_n is None else top_n
    evidence_parts: List[str] = []
    for chunk in list(chunks)[:limit]:
        evidence_parts.append(normalize(str(chunk.get("title", ""))))
        evidence_parts.append(normalize(str(chunk.get("text", ""))))
    evidence = "\n".join(part for part in evidence_parts if part)

    missing: List[str] = []
    for designator in designators:
        normalized = normalize(designator)
        pattern = re.compile(
            r"(?<!\w)" + re.escape(normalized) + r"(?!\w)"
        )
        if not pattern.search(evidence):
            missing.append(designator)

    return (not missing), missing
