"""
RAG Pipeline for SciFi-Bot.
Handles: query embedding → FAISS retrieval → prompt building → LLM generation.
"""
import pickle
from pathlib import Path

import numpy as np

from config import (
    MODEL_PATH, EMBEDDING_MODEL, EMBEDDING_PREFIX,
    N_GPU_LAYERS, N_CTX, N_BATCH, N_THREADS, TEMPERATURE, MAX_TOKENS, TOP_P,
    REPEAT_PENALTY, TOP_K_RETRIEVAL, SYSTEM_PROMPT,
    FAISS_INDEX_PATH, CHUNKS_PATH,
    USE_MLOCK, USE_MMAP, FLASH_ATTN, OFFLOAD_KQV,
    MAX_CONTEXT_TOKENS, CHUNK_TYPE_PRIORITY,
    CPU_ONLY_MODE, LOW_VRAM_MODE, N_GPU_LAYERS_LOW_VRAM,
)


class SciFiRAG:
    """RAG pipeline: retrieve sci-fi context and generate answers."""

    def __init__(self):
        self.llm = None
        self.embed_model = None
        self.faiss_index = None
        self.chunks = None
        self._loaded = False

    def load_models(self):
        """Load all models and data. Call once, cache the instance."""
        if self._loaded:
            return

        print("🔄 Loading SciFi-Bot models...")

        # ── Load LLM ──────────────────────────────────
        if Path(MODEL_PATH).exists():
            try:
                from llama_cpp import Llama
                print(f"   🧠 Loading LLM: {MODEL_PATH.name}")
                
                # Determine GPU layers based on mode
                if CPU_ONLY_MODE:
                    gpu_layers = 0
                    batch_size = 256
                    mode_str = "CPU-only"
                elif LOW_VRAM_MODE:
                    gpu_layers = N_GPU_LAYERS_LOW_VRAM
                    batch_size = 256
                    mode_str = f"low-VRAM (n_gpu_layers={gpu_layers})"
                else:
                    gpu_layers = N_GPU_LAYERS
                    batch_size = N_BATCH
                    mode_str = f"full GPU (n_gpu_layers={gpu_layers})"
                
                self.llm = Llama(
                    model_path=str(MODEL_PATH),
                    n_gpu_layers=gpu_layers,
                    n_ctx=N_CTX,
                    n_batch=batch_size,
                    n_threads=N_THREADS,
                    use_mlock=USE_MLOCK,
                    use_mmap=USE_MMAP,
                    flash_attn=FLASH_ATTN if gpu_layers > 0 else False,
                    offload_kqv=OFFLOAD_KQV if gpu_layers > 0 else False,
                    verbose=False,
                    chat_format="chatml",  # Phi-3 uses ChatML format
                )
                print(f"   ✅ LLM loaded in {mode_str} mode")
            except ImportError:
                print("   ⚠️ llama-cpp-python not installed. LLM will not be available.")
                print("      Install with: pip install llama-cpp-python")
                self.llm = None
            except Exception as e:
                print(f"   ❌ Failed to load LLM: {e}")
                self.llm = None
        else:
            print(f"   ⚠️ Model file not found: {MODEL_PATH}")
            print("      Download with: python download_model.py")
            self.llm = None

        # ── Load Embedding Model ──────────────────────
        print(f"   🧠 Loading embedding model: {EMBEDDING_MODEL}")
        from sentence_transformers import SentenceTransformer
        self.embed_model = SentenceTransformer(EMBEDDING_MODEL)
        print(f"   ✅ Embedding model loaded (dim: {self.embed_model.get_sentence_embedding_dimension()})")

        # ── Load FAISS Index ──────────────────────────
        if Path(FAISS_INDEX_PATH).exists() and Path(CHUNKS_PATH).exists():
            import faiss
            print("   📦 Loading FAISS index...")
            self.faiss_index = faiss.read_index(str(FAISS_INDEX_PATH))

            with open(CHUNKS_PATH, "rb") as f:
                self.chunks = pickle.load(f)

            print(f"   ✅ FAISS index loaded: {self.faiss_index.ntotal} vectors, {len(self.chunks)} chunks")
        else:
            print("   ⚠️ FAISS index not found. Run the data pipeline first.")
            self.faiss_index = None
            self.chunks = None

        self._loaded = True
        print("🚀 SciFi-Bot ready!\n")

    def embed_query(self, query: str) -> np.ndarray:
        """Embed a single query string."""
        embedding = self.embed_model.encode(
            [EMBEDDING_PREFIX + query],
            normalize_embeddings=True,
        )
        return np.array(embedding, dtype=np.float32)

    def retrieve(self, query: str, top_k: int = None) -> list[dict]:
        """
        Retrieve top-k relevant chunks for a query.

        Returns list of dicts with keys: chunk, score, rank
        """
        if self.faiss_index is None or self.chunks is None:
            return []

        if top_k is None:
            top_k = TOP_K_RETRIEVAL

        query_embedding = self.embed_query(query)
        scores, indices = self.faiss_index.search(query_embedding, top_k)

        results = []
        for rank, (score, idx) in enumerate(zip(scores[0], indices[0])):
            if idx < len(self.chunks) and idx >= 0:
                results.append({
                    "chunk": self.chunks[idx],
                    "score": float(score),
                    "rank": rank + 1,
                })

        return results

    def get_top_score(self, results: list[dict]) -> float:
        """Get the highest FAISS score from retrieval results."""
        if not results:
            return 0.0
        return results[0]["score"]

    def compress_context(self, retrieved: list[dict]) -> list[dict]:
        """
        Compress retrieved chunks to fit within token budget.
        
        Strategy:
        1. Deduplicate by title (keep best scoring chunk per title OR best priority type)
        2. Sort by chunk type priority (metadata > genre > plot_short > reception > plot_long)
        3. Enforce MAX_CONTEXT_TOKENS limit
        
        Returns filtered list of chunks.
        """
        if not retrieved:
            return []
        
        # Group chunks by title
        title_chunks: dict[str, list[dict]] = {}
        for r in retrieved:
            title = r["chunk"].get("title", "unknown")
            if title not in title_chunks:
                title_chunks[title] = []
            title_chunks[title].append(r)
        
        # For each title, select best chunk based on priority then score
        selected = []
        for title, chunks in title_chunks.items():
            # Sort by: chunk_type priority (ascending), then score (descending)
            def sort_key(r):
                chunk_type = r["chunk"].get("chunk_type", "plot_long")
                try:
                    priority = CHUNK_TYPE_PRIORITY.index(chunk_type)
                except ValueError:
                    priority = len(CHUNK_TYPE_PRIORITY)  # unknown types go last
                return (priority, -r["score"])
            
            chunks_sorted = sorted(chunks, key=sort_key)
            selected.append(chunks_sorted[0])  # best chunk for this title
        
        # Sort selected by score (highest first)
        selected.sort(key=lambda r: -r["score"])
        
        # Enforce token limit (approximate: 1 token ≈ 4 chars)
        compressed = []
        total_chars = 0
        char_limit = MAX_CONTEXT_TOKENS * 4
        
        for r in selected:
            text_len = len(r["chunk"]["text"])
            if total_chars + text_len <= char_limit:
                compressed.append(r)
                total_chars += text_len
            elif not compressed:
                # Always include at least one chunk (truncated if needed)
                compressed.append(r)
                break
        
        return compressed

    def build_prompt(self, query: str, retrieved: list[dict],
                     chat_context: dict = None) -> list[dict]:
        """
        Build the chat completion messages with context.

        Args:
            query: User question
            retrieved: Retrieved chunks from FAISS
            chat_context: Dict with 'summary' and 'recent_messages'
        """
        messages = [{"role": "system", "content": SYSTEM_PROMPT}]

        # Add conversation summary if exists
        if chat_context and chat_context.get("summary"):
            messages.append({
                "role": "system",
                "content": f"Previous conversation summary: {chat_context['summary']}"
            })

        # Add recent chat history
        if chat_context and chat_context.get("recent_messages"):
            # Skip the last user message (we'll add it with context below)
            recent = chat_context["recent_messages"]
            for msg in recent[:-1] if recent else []:
                messages.append(msg)

        # Build context from retrieved chunks (with compression)
        if retrieved:
            # Compress context to fit token budget
            compressed = self.compress_context(retrieved)
            
            context_parts = []
            for r in compressed:
                chunk = r["chunk"]
                context_parts.append(chunk["text"])

            context_text = "\n\n---\n\n".join(context_parts)

            user_msg = (
                f"### Sci-Fi Database Results:\n{context_text}\n\n"
                f"### Question:\n{query}\n\n"
                f"Answer based on the database results above. If the information "
                f"isn't in the results, say so honestly."
            )
        else:
            user_msg = query

        messages.append({"role": "user", "content": user_msg})
        return messages

    def generate(self, messages: list[dict]) -> str:
        """Generate a complete response (non-streaming)."""
        if self.llm is None:
            return "⚠️ LLM not loaded. Please download the model first (see README)."

        response = self.llm.create_chat_completion(
            messages=messages,
            temperature=TEMPERATURE,
            max_tokens=MAX_TOKENS,
            top_p=TOP_P,
            repeat_penalty=REPEAT_PENALTY,
        )

        return response["choices"][0]["message"]["content"]

    def generate_stream(self, messages: list[dict]):
        """Generate a streaming response. Yields tokens one by one."""
        if self.llm is None:
            yield "⚠️ LLM not loaded. Please download the model first (see README)."
            return

        stream = self.llm.create_chat_completion(
            messages=messages,
            temperature=TEMPERATURE,
            max_tokens=MAX_TOKENS,
            top_p=TOP_P,
            repeat_penalty=REPEAT_PENALTY,
            stream=True,
        )

        for chunk in stream:
            delta = chunk.get("choices", [{}])[0].get("delta", {})
            token = delta.get("content")
            if token:
                yield token

    def summarize_conversation(self, summarize_prompt: str) -> str:
        """Use the LLM to summarize old conversation turns."""
        if self.llm is None:
            return ""

        messages = [
            {"role": "system", "content": "You are a helpful assistant. Summarize the conversation concisely."},
            {"role": "user", "content": summarize_prompt},
        ]

        response = self.llm.create_chat_completion(
            messages=messages,
            temperature=0.3,
            max_tokens=150,
        )

        return response["choices"][0]["message"]["content"]

    def answer(self, query: str, chat_context: dict = None) -> dict:
        """
        Full RAG pipeline: retrieve → check → generate.

        Returns:
            {
                "response": str,
                "retrieved": list,
                "top_score": float,
                "sources": list of title strings,
            }
        """
        # Retrieve
        retrieved = self.retrieve(query)
        top_score = self.get_top_score(retrieved)

        # Build prompt
        messages = self.build_prompt(query, retrieved, chat_context)

        # Generate
        response = self.generate(messages)

        # Extract source titles
        sources = [r["chunk"]["title"] for r in retrieved if r["score"] > 0.2]

        return {
            "response": response,
            "retrieved": retrieved,
            "top_score": top_score,
            "sources": sources,
        }
