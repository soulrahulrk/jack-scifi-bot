"""
Evaluation script for SciFi-Bot.
Analyzes logged metrics to help calibrate thresholds.

Usage:
    python evaluate.py                    # Full report
    python evaluate.py --faiss-only       # FAISS score analysis only
    python evaluate.py --rejections-only  # Show rejected queries
"""
import argparse
import json
from collections import Counter
from pathlib import Path

from config import LOGS_DIR, FAISS_SCORE_THRESHOLD


def load_jsonl(filepath: Path) -> list[dict]:
    """Load JSON lines file."""
    if not filepath.exists():
        return []
    entries = []
    with open(filepath, "r", encoding="utf-8") as f:
        for line in f:
            try:
                entries.append(json.loads(line.strip()))
            except json.JSONDecodeError:
                continue
    return entries


def analyze_faiss_scores():
    """
    Analyze FAISS scores to help calibrate threshold.
    
    This helps answer:
    - What's the distribution of scores for accepted queries?
    - What's the distribution for rejected queries?
    - Is the current threshold (0.35) appropriate?
    """
    print("\n" + "=" * 60)
    print("📊 FAISS Score Analysis")
    print("=" * 60)
    
    scores_log = load_jsonl(LOGS_DIR / "faiss_scores.jsonl")
    
    if not scores_log:
        print("No FAISS scores logged yet. Use the chatbot first.")
        return
    
    accepted_scores = [e["top_score"] for e in scores_log if e.get("accepted", True)]
    rejected_scores = [e["top_score"] for e in scores_log if not e.get("accepted", True)]
    all_scores = [e["top_score"] for e in scores_log]
    
    print(f"\nTotal queries logged: {len(scores_log)}")
    print(f"  Accepted: {len(accepted_scores)}")
    print(f"  Rejected: {len(rejected_scores)}")
    print(f"\nCurrent threshold: {FAISS_SCORE_THRESHOLD}")
    
    if all_scores:
        print(f"\nAll scores:")
        print(f"  Min: {min(all_scores):.4f}")
        print(f"  Max: {max(all_scores):.4f}")
        print(f"  Mean: {sum(all_scores) / len(all_scores):.4f}")
    
    if accepted_scores:
        print(f"\nAccepted query scores:")
        print(f"  Min: {min(accepted_scores):.4f}")
        print(f"  Max: {max(accepted_scores):.4f}")
        print(f"  Mean: {sum(accepted_scores) / len(accepted_scores):.4f}")
    
    if rejected_scores:
        print(f"\nRejected query scores:")
        print(f"  Min: {min(rejected_scores):.4f}")
        print(f"  Max: {max(rejected_scores):.4f}")
        print(f"  Mean: {sum(rejected_scores) / len(rejected_scores):.4f}")
    
    # Score distribution buckets
    print("\nScore distribution:")
    buckets = {"0.0-0.2": 0, "0.2-0.35": 0, "0.35-0.5": 0, "0.5-0.7": 0, "0.7-1.0": 0}
    for score in all_scores:
        if score < 0.2:
            buckets["0.0-0.2"] += 1
        elif score < 0.35:
            buckets["0.2-0.35"] += 1
        elif score < 0.5:
            buckets["0.35-0.5"] += 1
        elif score < 0.7:
            buckets["0.5-0.7"] += 1
        else:
            buckets["0.7-1.0"] += 1
    
    for bucket, count in buckets.items():
        pct = count / len(all_scores) * 100 if all_scores else 0
        bar = "█" * int(pct / 2)
        marker = " ← threshold" if bucket == "0.2-0.35" else ""
        print(f"  {bucket}: {count:4d} ({pct:5.1f}%) {bar}{marker}")
    
    # Recommendations
    print("\n💡 Recommendations:")
    if accepted_scores and min(accepted_scores) < FAISS_SCORE_THRESHOLD:
        print(f"  ⚠️ Some accepted queries have scores below threshold!")
        print(f"     Consider lowering threshold to {min(accepted_scores):.3f}")
    if rejected_scores and max(rejected_scores) > FAISS_SCORE_THRESHOLD:
        print(f"  ⚠️ Some rejected queries have scores above threshold!")
        print(f"     Review these queries for false negatives.")


def analyze_rejections():
    """Analyze which queries were rejected and why."""
    print("\n" + "=" * 60)
    print("🚫 Rejection Analysis")
    print("=" * 60)
    
    query_log = load_jsonl(LOGS_DIR / "queries.jsonl")
    
    if not query_log:
        print("No queries logged yet. Use the chatbot first.")
        return
    
    rejected = [q for q in query_log if not q.get("allowed", True)]
    accepted = [q for q in query_log if q.get("allowed", True)]
    
    print(f"\nTotal queries: {len(query_log)}")
    print(f"  Accepted: {len(accepted)} ({len(accepted)/len(query_log)*100:.1f}%)")
    print(f"  Rejected: {len(rejected)} ({len(rejected)/len(query_log)*100:.1f}%)")
    
    if not rejected:
        print("\nNo rejections recorded.")
        return
    
    # Rejection reasons
    rejection_layers = Counter(q.get("rejection_layer", "unknown") for q in rejected)
    print("\nRejection by layer:")
    for layer, count in rejection_layers.most_common():
        print(f"  Layer {layer}: {count}")
    
    # Sample rejected queries
    print("\nSample rejected queries:")
    for q in rejected[:10]:
        print(f"  • \"{q['query'][:60]}...\"")
        print(f"    Layer: {q.get('rejection_layer')} | Reason: {q.get('reason', 'N/A')[:50]}")


def analyze_latency():
    """Analyze response latency."""
    print("\n" + "=" * 60)
    print("⏱️ Latency Analysis")
    print("=" * 60)
    
    query_log = load_jsonl(LOGS_DIR / "queries.jsonl")
    
    if not query_log:
        print("No queries logged yet.")
        return
    
    latencies = [q["latency_ms"] for q in query_log if q.get("latency_ms") is not None]
    
    if not latencies:
        print("No latency data recorded.")
        return
    
    print(f"\nQueries with latency data: {len(latencies)}")
    print(f"  Min: {min(latencies):.0f} ms")
    print(f"  Max: {max(latencies):.0f} ms")
    print(f"  Mean: {sum(latencies) / len(latencies):.0f} ms")
    
    # Latency buckets
    print("\nLatency distribution:")
    buckets = {"<1s": 0, "1-3s": 0, "3-5s": 0, "5-10s": 0, ">10s": 0}
    for lat in latencies:
        if lat < 1000:
            buckets["<1s"] += 1
        elif lat < 3000:
            buckets["1-3s"] += 1
        elif lat < 5000:
            buckets["3-5s"] += 1
        elif lat < 10000:
            buckets["5-10s"] += 1
        else:
            buckets[">10s"] += 1
    
    for bucket, count in buckets.items():
        pct = count / len(latencies) * 100
        bar = "█" * int(pct / 2)
        print(f"  {bucket:>5}: {count:4d} ({pct:5.1f}%) {bar}")


def full_report():
    """Generate full evaluation report."""
    print("\n" + "=" * 60)
    print("📋 SciFi-Bot Evaluation Report")
    print("=" * 60)
    
    analyze_faiss_scores()
    analyze_rejections()
    analyze_latency()
    
    print("\n" + "=" * 60)
    print("✅ Report complete")
    print("=" * 60)


def main():
    parser = argparse.ArgumentParser(description="Evaluate SciFi-Bot metrics")
    parser.add_argument("--faiss-only", action="store_true", help="FAISS score analysis only")
    parser.add_argument("--rejections-only", action="store_true", help="Show rejected queries")
    parser.add_argument("--latency-only", action="store_true", help="Latency analysis only")
    args = parser.parse_args()
    
    if args.faiss_only:
        analyze_faiss_scores()
    elif args.rejections_only:
        analyze_rejections()
    elif args.latency_only:
        analyze_latency()
    else:
        full_report()


if __name__ == "__main__":
    main()
