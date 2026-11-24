"""
Five live smoke questions for Orbitarium:
1. A normal factual question (Chandrayaan-3)
2. A contested question (Hubble tension / life on Mars)
3. A pronoun follow-up ("What about its rover?")
4. A fabricated / ungrounded entity (Zorgon Federation)
5. An off-topic coding request

Prints the status, source titles, and the first 200 characters of each answer.
"""

import asyncio
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

# Inject truststore for Windows SSL
try:
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

from app.config import settings
from app.rag.retrieve import HybridRetriever
from app.rag.rerank import RerankerService
from app.rag.generate import GenerationService


async def ask_question(gen, ret, rer, query, history=None):
    if history is None:
        history = []

    # 1. Query rewrite
    rewritten = await gen.rewrite_query(query, history)
    search_q = rewritten if rewritten else query

    # 2. Hybrid retrieve
    candidates = ret.retrieve(search_q, top_k=settings.TOP_K_RETRIEVAL)

    # 3. Rerank, per-article cap, and relevance gating
    top_chunks, is_relevant, top_score = rer.rerank(
        query=search_q,
        candidates=candidates,
        top_k=settings.TOP_K_RERANK,
        threshold=settings.RELEVANCE_THRESHOLD,
        max_chunks_per_article=settings.MAX_CHUNKS_PER_ARTICLE,
    )

    accumulated = ""
    sources = []
    model_name = "unknown"
    status = "unknown"

    async for event in gen.stream_chat(
        user_query=query,
        context_chunks=top_chunks,
        chat_history=history,
        is_grounded=is_relevant,
        rewritten_query=rewritten,
    ):
        ev = event.get("event")
        data = event.get("data", {})
        if ev == "token":
            accumulated += data.get("text", "")
        elif ev == "sources":
            sources = data
        elif ev == "done":
            model_name = data.get("model", "unknown")
            status = data.get("status", "unknown")

    return {
        "query": query,
        "rewritten": rewritten,
        "answer": accumulated.strip(),
        "sources": sources,
        "model": model_name,
        "status": status,
        "top_score": round(top_score, 3) if top_chunks else 0.0,
    }


async def main():
    print("=" * 70)
    print("RUNNING 5 LIVE TEST QUESTIONS")
    print("=" * 70)

    ret = HybridRetriever.get_instance()
    rer = RerankerService.get_instance()
    gen = GenerationService()

    tests = [
        {
            "category": "1. Normal Fact",
            "query": "What did the Chandrayaan-3 mission achieve near the lunar south pole?",
            "history": [],
        },
        {
            "category": "2. Contested Topic",
            "query": "How do scientists explain the Hubble tension, and what is the evidence for past life on Mars?",
            "history": [],
        },
        {
            "category": "3. Follow-up Question",
            "query": "What about its rover?",
            "history": [
                {
                    "role": "user",
                    "content": "What did the Chandrayaan-3 mission achieve?",
                },
                {
                    "role": "assistant",
                    "content": (
                        "Chandrayaan-3 made a soft landing near the lunar south pole "
                        "and deployed the Pragyan rover [1]."
                    ),
                },
            ],
        },
        {
            "category": "4. Made-up Astronomical Entity",
            "query": "Tell me about the Zorgon Federation's conquest of the Andromeda galaxy.",
            "history": [],
        },
        {
            "category": "5. Off-Topic Question",
            "query": "How do I write a Python script to reverse a linked list?",
            "history": [],
        },
    ]

    for t in tests:
        print(f"\n--- {t['category']} ---")
        print(f"Query: {t['query']}")
        res = await ask_question(gen, ret, rer, t["query"], t["history"])
        if res.get("rewritten") and res.get("rewritten") != t["query"]:
            print(f"Rewritten Query: {res['rewritten']}")
        print(f"Status: {res['status']}")
        print(f"Model Answered: {res['model']}")
        if res["sources"]:
            titles = []
            for source in res["sources"]:
                titles.append(f"{source.get('title', 'Unknown')} [{source.get('id')}]")
            print(f"Source Titles: {', '.join(titles)}")
        else:
            print("Source Titles: None (as expected)")
        print(f"Answer (first 200 chars): {res['answer'][:200]}")
        await asyncio.sleep(2.0)


if __name__ == "__main__":
    asyncio.run(main())
