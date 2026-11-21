#!/usr/bin/env python3
"""
RAG Engine - Ingestion Pipeline
Fetches corpus articles from Wikipedia via the MediaWiki API, cleans text,
chunks by section with overlap, extracts facet/year/image metadata, computes
BGE dense embeddings into a FAISS index, builds a BM25 sparse index, and
serializes artifacts to a configurable output directory for RAG retrieval.
"""

import os
import sys
import re
import json
import time
import pickle
import argparse
from collections import Counter
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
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

# Make the project root importable when running `python scripts/ingest.py`.
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.config import settings  # noqa: E402
from app.domain import get_domain  # noqa: E402

DEFAULT_SEED_PATH = ROOT_DIR / "config" / "seed_topics.yaml"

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


def fetch_wikipedia_extract(wiki_page: str, max_retries: int = 3) -> Dict[str, Any]:
    """
    Fetches a plain-text sectioned extract plus lead image from Wikipedia.

    Returns a dict with title, fullurl, extract, and image_url on success, or
    {"error": "<reason>"} for a missing page, a disambiguation page, or a
    failed request. Never raises.
    """
    url = "https://en.wikipedia.org/w/api.php"
    params = {
        "action": "query",
        "prop": "extracts|info|pageimages|pageprops",
        "inprop": "url",
        "explaintext": 1,
        "titles": wiki_page,
        "redirects": 1,
        "piprop": "thumbnail",
        "pithumbsize": 640,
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
                    return {"error": "no_pages_returned"}
                page_data = list(pages.values())[0]
                if "missing" in page_data:
                    print(f"[Warning] Page missing on Wikipedia: {wiki_page}")
                    return {"error": "missing"}
                if "disambiguation" in page_data.get("pageprops", {}):
                    print(f"[Warning] Disambiguation page on Wikipedia: {wiki_page}")
                    return {"error": "disambiguation"}
                return {
                    "title": page_data.get("title", wiki_page),
                    "fullurl": page_data.get("fullurl", f"https://en.wikipedia.org/wiki/{wiki_page}"),
                    "extract": page_data.get("extract", ""),
                    "image_url": page_data.get("thumbnail", {}).get("source"),
                }
        except Exception as e:
            if attempt == max_retries - 1:
                print(f"[Error] Failed to fetch {wiki_page}: {e}")
                return {"error": f"fetch_failed: {e}"}
            time.sleep(0.5 * (attempt + 1))
    return {"error": "fetch_failed"}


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


def process_topic(
    topic_meta: Dict[str, Any],
    max_chunks_per_topic: int = 14,
) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    """
    Fetches, cleans, and chunks a single topic.

    Returns (chunks, skip_reason). skip_reason is None on success; otherwise it
    names why the topic was unusable (missing, disambiguation, empty_extract,
    fewer_than_2_chunks, ...). Never raises for a single bad topic.
    """
    wiki_page = topic_meta.get("wiki_page") or topic_meta["title"].replace(" ", "_")
    doc_data = fetch_wikipedia_extract(wiki_page)
    if "error" in doc_data:
        return [], doc_data["error"]
    if not doc_data.get("extract"):
        return [], "empty_extract"

    facet_fields = [facet.metadata_field for facet in get_domain().facets]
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
            }
            # Carry every facet field defined by the active domain config.
            for field in facet_fields:
                chunk_dict[field] = topic_meta.get(field)
            chunk_dict["year"] = topic_meta.get("year")
            chunk_dict["image_url"] = doc_data.get("image_url")
            chunk_dict["text"] = chunk_text
            chunks.append(chunk_dict)
            if len(chunks) >= max_chunks_per_topic:
                break
        if len(chunks) >= max_chunks_per_topic:
            break

    # Validation: a topic that cannot yield at least 2 chunks is skipped.
    if len(chunks) < 2:
        return [], "fewer_than_2_chunks"

    return chunks, None


def simple_tokenize(text: str) -> List[str]:
    """Lightweight alphanumeric tokenizer for BM25."""
    return re.findall(r"\b[a-zA-Z0-9]{2,}\b", text.lower())


def build_ingest_report(
    seed_path: Path,
    out_dir: Path,
    domain,
    topics: List[Dict[str, Any]],
    all_chunks: List[Dict[str, Any]],
    skipped: List[Dict[str, Any]],
    under_3_chunks: List[Dict[str, Any]],
    dry_run: bool,
) -> Dict[str, Any]:
    """Builds the JSON-serializable payload written to ingest_report.json."""
    chunks_per_facet: Dict[str, Dict[str, int]] = {}
    for facet in domain.facets:
        counts = {value.value: 0 for value in facet.values}
        observed = Counter(str(chunk.get(facet.metadata_field)) for chunk in all_chunks)
        for key, count in observed.items():
            counts[key] = count
        chunks_per_facet[facet.metadata_field] = counts

    return {
        "seed": str(seed_path),
        "out_dir": str(out_dir),
        "domain": domain.app.name,
        "dry_run": dry_run,
        "totals": {
            "topics_requested": len(topics),
            "topics_ingested": len(topics) - len(skipped),
            "topics_skipped": len(skipped),
            "chunks_total": len(all_chunks),
        },
        "chunks_per_facet": chunks_per_facet,
        "topics_skipped": skipped,
        "topics_under_3_chunks": under_3_chunks,
    }


def main():
    parser = argparse.ArgumentParser(description="Ingest Wikipedia articles into the RAG index")
    parser.add_argument("--seed", default=str(DEFAULT_SEED_PATH), help="Seed topics YAML file")
    parser.add_argument("--out-dir", default=str(settings.DATA_DIR), help="Directory for index artifacts")
    parser.add_argument("--workers", type=int, default=10, help="Parallel download workers")
    parser.add_argument("--max-chunks", type=int, default=12, help="Max chunks per topic")
    parser.add_argument("--limit", type=int, default=None, help="Process only the first N topics")
    parser.add_argument("--dry-run", action="store_true", help="Fetch and chunk but write no index files")
    args = parser.parse_args()

    seed_path = Path(args.seed)
    if not seed_path.is_absolute():
        seed_path = ROOT_DIR / seed_path
    out_dir = Path(args.out_dir)
    if not out_dir.is_absolute():
        out_dir = ROOT_DIR / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    topics = load_seed_topics(seed_path)
    if args.limit:
        topics = topics[: args.limit]
        print(f"[Ingest] Limited to {args.limit} topics.")

    domain = get_domain()
    facet_fields = [facet.metadata_field for facet in domain.facets]
    print(f"[Ingest] Domain: {domain.app.name}; facet fields: {', '.join(facet_fields)}")

    all_chunks = []
    skipped: List[Dict[str, Any]] = []
    under_3_chunks: List[Dict[str, Any]] = []
    print(f"[Ingest] Fetching and chunking {len(topics)} topics with {args.workers} workers...")
    start_fetch = time.time()

    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {executor.submit(process_topic, t, args.max_chunks): t for t in topics}
        completed_count = 0
        for future in as_completed(futures):
            topic = futures[future]
            title = topic.get("title", "<unknown>")
            try:
                topic_chunks, skip_reason = future.result()
            except Exception as e:
                # Defensive: a single bad topic must never abort the whole ingest.
                print(f"[Error] Failed processing {title}: {e}")
                skipped.append({"title": title, "reason": f"exception: {e}"})
                topic_chunks, skip_reason = [], None

            if skip_reason:
                print(f"[Skip] {title}: {skip_reason}")
                skipped.append({"title": title, "reason": skip_reason})
            elif topic_chunks and len(topic_chunks) < 3:
                under_3_chunks.append({"title": title, "chunks": len(topic_chunks)})

            if topic_chunks:
                all_chunks.extend(topic_chunks)

            completed_count += 1
            if completed_count % 30 == 0 or completed_count == len(topics):
                print(f"[Ingest] Progress: {completed_count}/{len(topics)} topics processed ({len(all_chunks)} chunks total)")

    fetch_duration = time.time() - start_fetch
    print(f"[Ingest] Ingestion completed in {fetch_duration:.1f}s. Total chunks extracted: {len(all_chunks)}")

    # Always write the report, including for dry runs and fully failed runs.
    report = build_ingest_report(
        seed_path=seed_path,
        out_dir=out_dir,
        domain=domain,
        topics=topics,
        all_chunks=all_chunks,
        skipped=skipped,
        under_3_chunks=under_3_chunks,
        dry_run=args.dry_run,
    )
    report_path = out_dir / "ingest_report.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f"[Ingest] Wrote ingest report to {report_path}")
    print(f"[Ingest] Totals: {json.dumps(report['totals'])}")

    if args.dry_run:
        print("[Ingest] Dry run: fetch and chunk complete; no index files written.")
        if all_chunks:
            sample = {k: v for k, v in all_chunks[0].items() if k != "text"}
            sample["text_preview"] = all_chunks[0].get("text", "")[:200]
            print("[Ingest] Sample chunk metadata:")
            print(json.dumps(sample, ensure_ascii=False, indent=2))
        return

    if not all_chunks:
        print("[Error] No chunks were extracted. Aborting index build.")
        sys.exit(1)

    # Assign persistent integer IDs
    for idx, c in enumerate(all_chunks):
        c["id"] = idx

    # 1. Save metadata.json
    metadata_path = out_dir / "metadata.json"
    print(f"[Ingest] Writing metadata to {metadata_path}...")
    with open(metadata_path, "w", encoding="utf-8") as f:
        json.dump(all_chunks, f, ensure_ascii=False, indent=2)

    # 2. Build and save BM25 sparse index
    bm25_path = out_dir / "bm25.pkl"
    print(f"[Ingest] Tokenizing {len(all_chunks)} chunks for BM25...")
    tokenized_corpus = [simple_tokenize(f"{c['title']} {c['section']} {c['text']}") for c in all_chunks]
    bm25 = BM25Okapi(tokenized_corpus)
    print(f"[Ingest] Saving BM25 index to {bm25_path}...")
    with open(bm25_path, "wb") as f:
        pickle.dump({"bm25": bm25, "tokenized_corpus": tokenized_corpus}, f, protocol=pickle.HIGHEST_PROTOCOL)

    # 3. Build and save FAISS dense index
    index_path = out_dir / "index.faiss"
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
    print("RAG INGESTION COMPLETE")
    print("=" * 60)
    print(f"Output Directory:        {out_dir}")
    print(f"Total Topics Processed:  {len(topics) - len(skipped)}")
    print(f"Total Topics Skipped:    {len(skipped)}")
    print(f"Total Chunks Generated:  {len(all_chunks)}")
    print(f"Metadata Size:           {meta_size_mb:.2f} MB")
    print(f"BM25 Index Size:         {bm25_size_mb:.2f} MB")
    print(f"FAISS Index Size:        {index_size_mb:.2f} MB")
    print(f"Total Data Footprint:    {total_mb:.2f} MB")
    print("=" * 60)


if __name__ == "__main__":
    main()
