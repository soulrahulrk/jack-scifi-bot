"""
Build FAISS vector index from text chunks.
Embeds chunks using bge-small-en-v1.5 and stores in a FAISS index.

Usage:
    python data/build_index.py
"""
import json
import pickle
import sys
import os
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import (
    EMBEDDING_MODEL, EMBEDDING_PREFIX,
    FAISS_INDEX_PATH, CHUNKS_PATH, DATA_DIR, VECTORSTORE_DIR
)


def main():
    print("=" * 60)
    print("🚀 SciFi-Bot — Building FAISS Vector Index")
    print("=" * 60)

    # ── Load chunks ────────────────────────────────────
    chunks_json_path = DATA_DIR / "chunks.json"
    if not chunks_json_path.exists():
        print("   ❌ chunks.json not found. Run 'python data/build_chunks.py' first.")
        sys.exit(1)

    with open(chunks_json_path, "r", encoding="utf-8") as f:
        chunks = json.load(f)

    print(f"   📄 Loaded {len(chunks):,} chunks")

    if not chunks:
        print("   ❌ No chunks to index.")
        sys.exit(1)

    # ── Load embedding model ──────────────────────────
    print(f"   🧠 Loading embedding model: {EMBEDDING_MODEL}")
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(EMBEDDING_MODEL)
    print(f"   ✅ Model loaded (dimension: {model.get_sentence_embedding_dimension()})")

    # ── Embed all chunks ──────────────────────────────
    print(f"   🔄 Embedding {len(chunks):,} chunks (this may take 5-20 minutes on CPU)...")

    texts = [EMBEDDING_PREFIX + chunk["text"] for chunk in chunks]

    start_time = time.time()
    embeddings = model.encode(
        texts,
        batch_size=64,
        show_progress_bar=True,
        normalize_embeddings=True,  # normalize for cosine similarity via inner product
    )
    elapsed = time.time() - start_time

    print(f"   ✅ Embedding complete in {elapsed:.1f}s")
    print(f"      Shape: {embeddings.shape}")
    print(f"      Speed: {len(chunks)/elapsed:.1f} chunks/sec")

    # ── Build FAISS index ─────────────────────────────
    print("   📦 Building FAISS index...")
    import faiss

    dimension = embeddings.shape[1]
    embeddings_np = np.array(embeddings, dtype=np.float32)

    # Use IndexFlatIP (Inner Product) since embeddings are normalized
    # This is equivalent to cosine similarity
    index = faiss.IndexFlatIP(dimension)
    index.add(embeddings_np)

    print(f"   ✅ FAISS index built: {index.ntotal} vectors, {dimension} dimensions")

    # ── Save index and metadata ───────────────────────
    VECTORSTORE_DIR.mkdir(parents=True, exist_ok=True)

    faiss.write_index(index, str(FAISS_INDEX_PATH))
    print(f"   💾 Index saved: {FAISS_INDEX_PATH}")

    # Save chunk metadata (everything except embeddings)
    with open(CHUNKS_PATH, "wb") as f:
        pickle.dump(chunks, f)
    print(f"   💾 Chunks saved: {CHUNKS_PATH}")

    # ── Verify with a test query ──────────────────────
    print("\n   🧪 Quick verification test:")
    test_query = "space exploration time travel wormhole"
    query_embedding = model.encode(
        [EMBEDDING_PREFIX + test_query],
        normalize_embeddings=True
    )
    scores, indices = index.search(np.array(query_embedding, dtype=np.float32), 3)

    for rank, (score, idx) in enumerate(zip(scores[0], indices[0])):
        chunk = chunks[idx]
        title = chunk.get("title", "Unknown")
        year = chunk.get("year", "?")
        print(f"      #{rank+1} [{score:.3f}] {title} ({year})")

    # File sizes
    index_size = os.path.getsize(FAISS_INDEX_PATH) / (1024 * 1024)
    chunks_size = os.path.getsize(CHUNKS_PATH) / (1024 * 1024)
    print(f"\n   📊 File sizes: index={index_size:.1f} MB, chunks={chunks_size:.1f} MB")
    print("   ✅ Vector index ready!")


if __name__ == "__main__":
    main()
