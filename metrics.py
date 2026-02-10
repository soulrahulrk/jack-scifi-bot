"""
Metrics and logging for SciFi-Bot.
Logs queries, FAISS scores, rejections, and response latency for evaluation.

Usage:
    from metrics import QueryLogger
    logger = QueryLogger()
    logger.log_query(query, guardrail_result, faiss_scores, latency)
"""
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from config import LOGS_DIR, ENABLE_QUERY_LOGGING, FAISS_SCORES_LOG, QUERY_LOG


class QueryLogger:
    """
    Logs query metrics for offline evaluation.
    
    Logged data:
    - Query text (anonymized if needed)
    - Guardrail results (which layer passed/failed)
    - FAISS scores (for threshold calibration)
    - Response latency
    - Whether query was accepted/rejected
    """
    
    def __init__(self):
        self.enabled = ENABLE_QUERY_LOGGING
        if self.enabled:
            LOGS_DIR.mkdir(parents=True, exist_ok=True)
    
    def log_query(
        self,
        query: str,
        guardrail_result: dict,
        faiss_scores: Optional[list[float]] = None,
        latency_ms: Optional[float] = None,
        response_tokens: Optional[int] = None,
    ):
        """
        Log a single query with all metrics.
        
        Args:
            query: User query text
            guardrail_result: Dict from SciFiGuardrails.check_query()
            faiss_scores: List of top-k FAISS scores
            latency_ms: Response generation time in milliseconds
            response_tokens: Number of tokens in response
        """
        if not self.enabled:
            return
            
        timestamp = datetime.now().isoformat()
        
        # Main query log
        log_entry = {
            "timestamp": timestamp,
            "query": query,
            "allowed": guardrail_result.get("allowed", True),
            "rejection_layer": guardrail_result.get("rejection_layer"),
            "reason": guardrail_result.get("reason"),
            "keyword_pass": guardrail_result.get("keyword_pass"),
            "embedding_pass": guardrail_result.get("embedding_pass"),
            "faiss_pass": guardrail_result.get("faiss_pass"),
            "confidence": guardrail_result.get("confidence"),
            "faiss_top_score": faiss_scores[0] if faiss_scores else None,
            "latency_ms": latency_ms,
            "response_tokens": response_tokens,
        }
        
        self._append_jsonl(QUERY_LOG, log_entry)
        
        # Separate FAISS scores log (for calibration)
        if faiss_scores:
            faiss_entry = {
                "timestamp": timestamp,
                "query_hash": hash(query) % 10000,  # Anonymized identifier
                "scores": faiss_scores,
                "top_score": faiss_scores[0],
                "accepted": guardrail_result.get("allowed", True),
            }
            self._append_jsonl(FAISS_SCORES_LOG, faiss_entry)
    
    def _append_jsonl(self, filepath: Path, data: dict):
        """Append a JSON line to a log file."""
        try:
            with open(filepath, "a", encoding="utf-8") as f:
                f.write(json.dumps(data) + "\n")
        except Exception as e:
            # Logging should never crash the app
            print(f"Warning: Failed to write log: {e}")


class LatencyTimer:
    """Context manager to measure latency."""
    
    def __init__(self):
        self.start_time = None
        self.end_time = None
    
    def __enter__(self):
        self.start_time = time.perf_counter()
        return self
    
    def __exit__(self, *args):
        self.end_time = time.perf_counter()
    
    @property
    def elapsed_ms(self) -> float:
        """Return elapsed time in milliseconds."""
        if self.start_time is None or self.end_time is None:
            return 0.0
        return (self.end_time - self.start_time) * 1000


def load_faiss_scores_log() -> list[dict]:
    """Load all FAISS scores from log for analysis."""
    if not FAISS_SCORES_LOG.exists():
        return []
    
    scores = []
    with open(FAISS_SCORES_LOG, "r", encoding="utf-8") as f:
        for line in f:
            try:
                scores.append(json.loads(line.strip()))
            except json.JSONDecodeError:
                continue
    return scores


def load_query_log() -> list[dict]:
    """Load all queries from log for analysis."""
    if not QUERY_LOG.exists():
        return []
    
    queries = []
    with open(QUERY_LOG, "r", encoding="utf-8") as f:
        for line in f:
            try:
                queries.append(json.loads(line.strip()))
            except json.JSONDecodeError:
                continue
    return queries
