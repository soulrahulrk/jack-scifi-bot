"""
Three-layer domain restriction for SciFi-Bot (V2).
Ensures the bot only answers questions about sci-fi movies and TV series.

Layer 1a: Keyword gate (fast pre-filter for obvious rejects)
Layer 1b: Embedding-based domain classifier (semantic check)
Layer 2: FAISS relevance score threshold
Layer 3: System prompt (handled in RAG pipeline)

V2 Changes:
- Added embedding-based domain classifier using anchor texts
- Clear rejection reasons indicating which layer rejected
- All thresholds configurable in config.py
"""
import sqlite3
import numpy as np
from config import (
    SCIFI_KEYWORDS, FAISS_SCORE_THRESHOLD, DB_PATH,
    DOMAIN_ANCHOR_POSITIVE, DOMAIN_ANCHOR_NEGATIVE,
    DOMAIN_SIMILARITY_THRESHOLD, DOMAIN_MIN_POSITIVE_SCORE,
)


class SciFiGuardrails:
    """
    Three-layer domain restriction system (V2).
    
    Layer 1a: Keyword check (cheap, fast early-reject)
    Layer 1b: Embedding similarity to domain anchors (semantic check)
    Layer 2: FAISS retrieval score threshold
    Layer 3: System prompt (enforced in LLM)
    """

    def __init__(self, embed_model=None):
        """
        Initialize guardrails.
        
        Args:
            embed_model: Optional SentenceTransformer model for embedding-based checks.
                        If None, Layer 1b is skipped (keyword-only mode).
        """
        self.keywords = set(kw.lower() for kw in SCIFI_KEYWORDS)
        self.title_keywords = set()
        self.score_threshold = FAISS_SCORE_THRESHOLD
        self.embed_model = embed_model
        
        # Pre-compute anchor embeddings if model provided
        self._positive_anchor_emb = None
        self._negative_anchor_emb = None
        if embed_model is not None:
            self._precompute_anchors()
        
        self._load_title_keywords()

    def _precompute_anchors(self):
        """
        Pre-compute embeddings for domain anchor texts.
        
        Why anchors?
        - "This is about sci-fi movies" → positive anchor
        - "This is NOT about movies" → negative anchor
        - User queries closer to positive anchor are on-topic
        - This catches semantic intent, not just keywords
        """
        if self.embed_model is None:
            return
            
        # Embed both anchors (normalized for cosine similarity)
        embeddings = self.embed_model.encode(
            [DOMAIN_ANCHOR_POSITIVE, DOMAIN_ANCHOR_NEGATIVE],
            normalize_embeddings=True,
        )
        self._positive_anchor_emb = embeddings[0]
        self._negative_anchor_emb = embeddings[1]

    def _load_title_keywords(self):
        """Load movie/show titles from DB as additional keywords."""
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()

            cursor.execute("SELECT title FROM movies WHERE title IS NOT NULL")
            for (title,) in cursor.fetchall():
                self.title_keywords.add(title.lower())
                # Also add individual words from multi-word titles
                for word in title.lower().split():
                    if len(word) > 3:  # skip short words like "the", "a"
                        self.title_keywords.add(word)

            cursor.execute("SELECT title FROM tv_shows WHERE title IS NOT NULL")
            for (title,) in cursor.fetchall():
                self.title_keywords.add(title.lower())
                for word in title.lower().split():
                    if len(word) > 3:
                        self.title_keywords.add(word)

            conn.close()
        except Exception:
            pass  # DB might not exist yet during first run

    def keyword_check(self, query: str) -> tuple[bool, float, str]:
        """
        Layer 1a: Fast keyword-based pre-filter.
        
        This is a CHEAP heuristic to quickly reject obvious off-topic queries
        before running the more expensive embedding check.

        Returns:
            (passes: bool, confidence: float 0-1, reason: str)
        """
        query_lower = query.lower()
        query_words = set(query_lower.split())

        matches = 0

        # Check phrase-level keywords (e.g., "star wars", "time travel")
        for kw in self.keywords:
            if " " in kw:
                if kw in query_lower:
                    matches += 2  # phrase matches are stronger
            else:
                if kw in query_words:
                    matches += 1

        # Check title keywords
        for title_kw in self.title_keywords:
            if " " in title_kw:
                if title_kw in query_lower:
                    matches += 3  # exact title match is strongest
            else:
                if title_kw in query_words:
                    matches += 1

        # Calculate confidence
        confidence = min(matches / 3.0, 1.0)  # 3+ matches = full confidence
        passes = matches > 0
        
        if passes:
            reason = f"Keyword match (score: {matches})"
        else:
            reason = "No sci-fi/movie keywords found"

        return passes, confidence, reason

    def embedding_domain_check(self, query: str) -> tuple[bool, float, str]:
        """
        Layer 1b: Embedding-based domain classifier.
        
        Compares query embedding to two anchor texts:
        - Positive: "This is a question about science fiction movies or TV series"
        - Negative: "This is NOT a question about movies or television"
        
        The query passes if:
        1. similarity(query, positive) > similarity(query, negative) + threshold
        2. similarity(query, positive) > minimum absolute threshold
        
        Why this works:
        - Captures semantic intent, not just keywords
        - "movies about cooking in space" → high positive sim (about movies)
        - "how to cook pasta" → high negative sim (not about movies)
        
        Returns:
            (passes: bool, margin: float, reason: str)
        """
        if self.embed_model is None or self._positive_anchor_emb is None:
            # No embedding model → skip this layer (always pass)
            return True, 0.5, "Embedding check skipped (no model)"
        
        # Embed the query
        query_emb = self.embed_model.encode(
            [query],
            normalize_embeddings=True,
        )[0]
        
        # Cosine similarity (dot product since normalized)
        sim_positive = float(np.dot(query_emb, self._positive_anchor_emb))
        sim_negative = float(np.dot(query_emb, self._negative_anchor_emb))
        
        margin = sim_positive - sim_negative
        
        # Decision logic
        passes_margin = margin > DOMAIN_SIMILARITY_THRESHOLD
        passes_absolute = sim_positive > DOMAIN_MIN_POSITIVE_SCORE
        passes = passes_margin and passes_absolute
        
        if passes:
            reason = f"Domain check passed (pos={sim_positive:.3f}, neg={sim_negative:.3f}, margin={margin:.3f})"
        else:
            if not passes_absolute:
                reason = f"Low domain relevance (pos={sim_positive:.3f} < {DOMAIN_MIN_POSITIVE_SCORE})"
            else:
                reason = f"Query closer to off-topic (pos={sim_positive:.3f}, neg={sim_negative:.3f}, margin={margin:.3f})"
        
        return passes, margin, reason

    def faiss_score_check(self, top_score: float) -> tuple[bool, str]:
        """
        Layer 2: Check if FAISS retrieval score indicates relevance.

        Args:
            top_score: The highest similarity score from FAISS search

        Returns:
            (passes: bool, reason: str)
        """
        if top_score >= self.score_threshold:
            return True, f"Relevant content found (score: {top_score:.3f})"
        else:
            return False, f"Low relevance (score: {top_score:.3f} < threshold {self.score_threshold})"

    def check_query(self, query: str, faiss_top_score: float | None = None) -> dict:
        """
        Run all guardrail layers on a query.
        
        Evaluation order:
        1. Layer 1a: Keyword check (fast reject)
        2. Layer 1b: Embedding domain check (semantic)
        3. Layer 2: FAISS score check (retrieval quality)
        4. Layer 3: System prompt (handled by LLM, not here)

        Returns dict with:
            - allowed: bool — whether to proceed with LLM
            - reason: str — explanation (which layer rejected and why)
            - rejection_layer: str | None — which layer rejected ("1a", "1b", "2", None)
            - keyword_pass: bool
            - embedding_pass: bool
            - faiss_pass: bool | None
            - confidence: float
            - details: dict — raw scores for logging/debugging
        """
        # Layer 1a: Keyword check
        keyword_pass, keyword_conf, keyword_reason = self.keyword_check(query)
        
        # Layer 1b: Embedding domain check
        embedding_pass, embedding_margin, embedding_reason = self.embedding_domain_check(query)

        result = {
            "allowed": True,
            "reason": "Query appears to be about sci-fi",
            "rejection_layer": None,
            "keyword_pass": keyword_pass,
            "embedding_pass": embedding_pass,
            "faiss_pass": None,
            "confidence": keyword_conf,
            "details": {
                "keyword_reason": keyword_reason,
                "embedding_reason": embedding_reason,
                "embedding_margin": embedding_margin,
            },
        }

        # Early rejection: both keyword AND embedding failed
        if not keyword_pass and not embedding_pass:
            result["allowed"] = False
            result["rejection_layer"] = "1a+1b"
            result["reason"] = f"Off-topic: {keyword_reason}; {embedding_reason}"
            return result
        
        # Embedding check failed but keywords passed → proceed cautiously (Layer 3 will verify)
        if not embedding_pass and keyword_pass:
            result["confidence"] = keyword_conf * 0.5
            result["reason"] = f"Keyword match, but {embedding_reason}. LLM will verify."

        # If we have FAISS score, check Layer 2
        if faiss_top_score is not None:
            faiss_pass, faiss_reason = self.faiss_score_check(faiss_top_score)
            result["faiss_pass"] = faiss_pass
            result["details"]["faiss_reason"] = faiss_reason

            if faiss_pass:
                # FAISS found relevant content → strong signal
                result["allowed"] = True
                result["reason"] = faiss_reason
                result["confidence"] = max(keyword_conf, faiss_top_score)
            elif not keyword_pass and not embedding_pass:
                # All layers failed → reject
                result["allowed"] = False
                result["rejection_layer"] = "2"
                result["reason"] = f"No relevant content: {faiss_reason}"
            else:
                # Some earlier layer passed, FAISS low → let LLM decide (Layer 3)
                result["allowed"] = True
                result["reason"] = f"Weak retrieval ({faiss_reason}). LLM will verify."
                result["confidence"] = max(keyword_conf, embedding_margin) * 0.5
        elif not keyword_pass and not embedding_pass:
            # No FAISS score and both Layer 1 checks failed → reject early
            result["allowed"] = False
            result["rejection_layer"] = "1a+1b"
            result["reason"] = f"Off-topic: {keyword_reason}; {embedding_reason}"

        return result

    @staticmethod
    def get_rejection_message() -> str:
        """Standard rejection message for off-topic queries."""
        return (
            "🤖 Hey! I'm **Jack**, your sci-fi movie expert. "
            "I can only help with **sci-fi movies and TV shows** — "
            "plots, cast, directors, recommendations, and ratings!\n\n"
            "Try asking:\n"
            "• \"Best sci-fi movies of 2024?\"\n"
            "• \"Explain the plot of Dune\"\n"
            "• \"Shows like Black Mirror?\""
        )
