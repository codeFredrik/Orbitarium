#!/usr/bin/env python3
"""
Chronicle - Ingestion Pipeline
Fetches historical corpus articles from Wikipedia via MediaWiki API,
cleans text, chunks by section with overlap, extracts rich metadata,
computes BGE dense embeddings into a FAISS index, builds BM25 sparse index,
and serializes artifacts to data/ for production RAG retrieval.
"""

import os
import sys
import re
import json
import time
import pickle
import argparse
from pathlib import Path
from typing import List, Dict, Any, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed

# Inject system certificate store for Windows SSL reliability
try:
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

import yaml
import httpx
import torch
import numpy as np
import faiss
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer

# Constants & Paths
ROOT_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT_DIR / "config" / "seed_topics.yaml"
DATA_DIR = ROOT_DIR / "data"

DISCARD_SECTIONS = {
    "see also",
    "references",
    "further reading",
    "external links",
    "notes",
    "bibliography",
    "sources",
    "citations",
    "footnotes",
    "gallery",
    "discography",
    "filmography",
    "explanatory notes",
    "popular culture",
    "in popular culture",
}

USER_AGENT = "ChronicleHistoryBot/1.0 (https://huggingface.co/spaces/chronicle-history; historical_rag_research)"


def load_seed_topics(config_path: Path) -> List[Dict[str, Any]]:
    """Loads seed topics from YAML config."""
    with open(config_path, "r", encoding="utf-8") as f:
        topics = yaml.safe_load(f)
    print(f"[Ingest] Loaded {len(topics)} seed topics from {config_path}")
    return topics


def fetch_wikipedia_extract(wiki_page: str, max_retries: int = 3) -> Optional[Dict[str, Any]]:
    """Fetches plain-text sectioned extract from Wikipedia MediaWiki API."""
    url = "https://en.wikipedia.org/w/api.php"
    params = {
        "action": "query",
        "prop": "extracts|info",
        "inprop": "url",
        "explaintext": 1,
        "titles": wiki_page,
        "redirects": 1,
        "format": "json",
    }
    headers = {"User-Agent": USER_AGENT}

    for attempt in range(max_retries):
        try:
            with httpx.Client(timeout=15.0) as client:
                resp = client.get(url, params=params, headers=headers)
                resp.raise_for_status()
                data = resp.json()
                pages = data.get("query", {}).get("pages", {})
                if not pages:
                    return None
                page_data = list(pages.values())[0]
                if "missing" in page_data:
                    print(f"[Warning] Page missing on Wikipedia: {wiki_page}")
                    return None
                return {
                    "title": page_data.get("title", wiki_page),
                    "fullurl": page_data.get("fullurl", f"https://en.wikipedia.org/wiki/{wiki_page}"),
                    "extract": page_data.get("extract", ""),
                }
        except Exception as e:
            if attempt == max_retries - 1:
                print(f"[Error] Failed to fetch {wiki_page}: {e}")
                return None
            time.sleep(0.5 * (attempt + 1))
    return None


def split_into_sections(text: str) -> List[Dict[str, str]]:
    """Splits plain text MediaWiki extract into structured sections."""
    lines = text.splitlines()
    sections = []
    current_title = "Overview"
    current_lines = []

    heading_pattern = re.compile(r"^(=+)\s*(.*?)\s*\1$")

    for line in lines:
        stripped = line.strip()
        match = heading_pattern.match(stripped)
        if match:
            if current_lines:
                sec_text = "\n".join(current_lines).strip()
                if sec_text:
                    sections.append({"section": current_title, "text": sec_text})
                current_lines = []
            heading_text = match.group(2).strip()
            current_title = heading_text
        else:
            current_lines.append(line)

    if current_lines:
        sec_text = "\n".join(current_lines).strip()
        if sec_text:
            sections.append({"section": current_title, "text": sec_text})

    # Filter out discarded sections
    filtered_sections = []
    for s in sections:
        if s["section"].lower() in DISCARD_SECTIONS:
            continue
        filtered_sections.append(s)

    return filtered_sections


def split_section_into_chunks(
    text: str,
    target_words: int = 320,
    overlap_words: int = 45,
    min_words: int = 35,
) -> List[str]:
    """
    Splits text into chunks of roughly target_words (approx 400-500 tokens)
    with overlap on sentence boundaries.
    """
    words = text.split()
    if len(words) <= target_words:
        if len(words) >= min_words:
            return [text.strip()]
        return []

    sentence_end = re.compile(r"(?<=[.!?])\s+")
    sentences = sentence_end.split(text.strip())

    chunks = []
    curr_sentences = []
    curr_word_count = 0

    for sentence in sentences:
        s_words = len(sentence.split())
        if not sentence.strip():
            continue

        if curr_word_count + s_words > target_words and curr_sentences:
            chunk_str = " ".join(curr_sentences).strip()
            if len(chunk_str.split()) >= min_words:
                chunks.append(chunk_str)

            overlap_sentences = []
            overlap_count = 0
            for prev_s in reversed(curr_sentences):
                p_count = len(prev_s.split())
                if overlap_count + p_count <= overlap_words:
                    overlap_sentences.insert(0, prev_s)
                    overlap_count += p_count
                else:
                    break

            curr_sentences = list(overlap_sentences)
            curr_word_count = overlap_count

        curr_sentences.append(sentence)
        curr_word_count += s_words

    if curr_sentences:
        chunk_str = " ".join(curr_sentences).strip()
        if len(chunk_str.split()) >= min_words:
            chunks.append(chunk_str)

    return chunks


def process_topic(topic_meta: Dict[str, Any], max_chunks_per_topic: int = 14) -> List[Dict[str, Any]]:
    """Fetches, cleans, and chunks a single topic."""
    wiki_page = topic_meta.get("wiki_page", topic_meta["title"].replace(" ", "_"))
    doc_data = fetch_wikipedia_extract(wiki_page)
    if not doc_data or not doc_data.get("extract"):
        return []

    sections = split_into_sections(doc_data["extract"])
    chunks = []

    for sec in sections:
        sec_title = sec["section"]
        sec_text = sec["text"]
        text_chunks = split_section_into_chunks(sec_text)

        for chunk_text in text_chunks:
            chunk_dict = {
                "title": topic_meta["title"],
                "section": sec_title,
                "url": doc_data["fullurl"],
                "era": topic_meta.get("era", "Unknown"),
                "region": topic_meta.get("region", "Global"),
                "approx_years": topic_meta.get("approx_years", ""),
                "text": chunk_text,
            }
            chunks.append(chunk_dict)
            if len(chunks) >= max_chunks_per_topic:
                break
        if len(chunks) >= max_chunks_per_topic:
            break

    return chunks


def simple_tokenize(text: str) -> List[str]:
    """Lightweight alphanumeric tokenizer for BM25."""
    return re.findall(r"\b[a-zA-Z0-9]{2,}\b", text.lower())


def main():
    parser = argparse.ArgumentParser(description="Ingest Wikipedia articles into Chronicle RAG index")
    parser.add_argument("--workers", type=int, default=10, help="Parallel download workers")
    parser.add_argument("--max-chunks", type=int, default=12, help="Max chunks per topic")
    parser.add_argument("--limit", type=int, default=None, help="Limit number of topics to ingest (for testing)")
    args = parser.parse_args()

    DATA_DIR.mkdir(parents=True, exist_ok=True)

    topics = load_seed_topics(CONFIG_PATH)
    if args.limit:
        topics = topics[: args.limit]
        print(f"[Ingest] Limited to {args.limit} topics.")

    all_chunks = []
    print(f"[Ingest] Fetching and chunking {len(topics)} topics with {args.workers} workers...")
    start_fetch = time.time()

    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {executor.submit(process_topic, t, args.max_chunks): t for t in topics}
        completed_count = 0
        for future in as_completed(futures):
            topic = futures[future]
            try:
                topic_chunks = future.result()
                all_chunks.extend(topic_chunks)
            except Exception as e:
                print(f"[Error] Failed processing {topic.get('title')}: {e}")
            completed_count += 1
            if completed_count % 30 == 0 or completed_count == len(topics):
                print(f"[Ingest] Progress: {completed_count}/{len(topics)} topics processed ({len(all_chunks)} chunks total)")

    fetch_duration = time.time() - start_fetch
    print(f"[Ingest] Ingestion completed in {fetch_duration:.1f}s. Total chunks extracted: {len(all_chunks)}")

    if not all_chunks:
        print("[Error] No chunks were extracted. Aborting index build.")
        sys.exit(1)

    # Assign persistent integer IDs
    for idx, c in enumerate(all_chunks):
        c["id"] = idx

    # 1. Save metadata.json
    metadata_path = DATA_DIR / "metadata.json"
    print(f"[Ingest] Writing metadata to {metadata_path}...")
    with open(metadata_path, "w", encoding="utf-8") as f:
        json.dump(all_chunks, f, ensure_ascii=False, indent=2)

    # 2. Build and save BM25 sparse index
    bm25_path = DATA_DIR / "bm25.pkl"
    print(f"[Ingest] Tokenizing {len(all_chunks)} chunks for BM25...")
    tokenized_corpus = [simple_tokenize(f"{c['title']} {c['section']} {c['text']}") for c in all_chunks]
    bm25 = BM25Okapi(tokenized_corpus)
    print(f"[Ingest] Saving BM25 index to {bm25_path}...")
    with open(bm25_path, "wb") as f:
        pickle.dump({"bm25": bm25, "tokenized_corpus": tokenized_corpus}, f, protocol=pickle.HIGHEST_PROTOCOL)

    # 3. Build and save FAISS dense index
    index_path = DATA_DIR / "index.faiss"
    print("[Ingest] Loading embedding model BAAI/bge-base-en-v1.5...")
    torch.set_num_threads(6)
    embed_model = SentenceTransformer("BAAI/bge-base-en-v1.5", device="cpu")

    corpus_texts = [f"Title: {c['title']} | Section: {c['section']}\n{c['text']}" for c in all_chunks]
    print(f"[Ingest] Encoding {len(corpus_texts)} passages on CPU (batch_size=32)...")
    start_embed = time.time()
    with torch.inference_mode():
        embeddings = embed_model.encode(
            corpus_texts,
            batch_size=32,
            show_progress_bar=True,
            normalize_embeddings=True,
        )
    embed_duration = time.time() - start_embed
    print(f"[Ingest] Dense embeddings generated in {embed_duration:.1f}s. Shape: {embeddings.shape}")

    dim = embeddings.shape[1]
    faiss_index = faiss.IndexFlatIP(dim)
    faiss_index.add(np.ascontiguousarray(embeddings, dtype=np.float32))

    print(f"[Ingest] Saving FAISS index to {index_path}...")
    faiss.write_index(faiss_index, str(index_path))

    # Print summary & storage sizes
    meta_size_mb = metadata_path.stat().st_size / (1024 * 1024)
    bm25_size_mb = bm25_path.stat().st_size / (1024 * 1024)
    index_size_mb = index_path.stat().st_size / (1024 * 1024)
    total_mb = meta_size_mb + bm25_size_mb + index_size_mb

    print("\n" + "=" * 60)
    print("CHRONICLE INGESTION COMPLETE")
    print("=" * 60)
    print(f"Total Topics Processed:  {len(topics)}")
    print(f"Total Chunks Generated:  {len(all_chunks)}")
    print(f"Metadata Size:           {meta_size_mb:.2f} MB")
    print(f"BM25 Index Size:         {bm25_size_mb:.2f} MB")
    print(f"FAISS Index Size:        {index_size_mb:.2f} MB")
    print(f"Total Data Footprint:    {total_mb:.2f} MB")
    print("=" * 60)


if __name__ == "__main__":
    main()
