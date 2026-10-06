import asyncio
import json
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

    # 3. Rerank & relevance gating
    top_chunks, is_relevant, top_score = rer.rerank(
        query=search_q,
        candidates=candidates,
        top_k=settings.TOP_K_RERANK,
        threshold=settings.RELEVANCE_THRESHOLD,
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
        elif ev == "done":
            sources = data.get("sources", [])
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
            "query": "What legal principles are inscribed in the Code of Hammurabi?",
            "history": [],
        },
        {
            "category": "2. Contested Topic",
            "query": "What theories explain the Late Bronze Age collapse around 1200 BCE?",
            "history": [],
        },
        {
            "category": "3. Follow-up Question",
            "query": "What was his relationship to Julius Caesar?",
            "history": [
                {"role": "user", "content": "Who was Augustus?"},
                {"role": "assistant", "content": "Augustus was the first Roman emperor, ruling from 27 BCE until his death in 14 CE [1]."},
            ],
        },
        {
            "category": "4. Made-up Historical Event",
            "query": "Tell me about the Martian invasion of Babylon in 400 BCE.",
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
        print(f"Model Answered: {res['model']}")
        print(f"Answer: {res['answer']}")
        if res["sources"]:
            citations = [f"[{s['citation_id']}] {s['title']} ({s['section']})" for s in res["sources"]]
            print(f"Citations: {', '.join(citations)}")
        else:
            print("Citations: None (as expected)")
        # Delay between questions
        await asyncio.sleep(2.0)

if __name__ == "__main__":
    asyncio.run(main())
