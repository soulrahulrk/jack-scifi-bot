"""
Wikipedia Plot Ingestion Script for SciFi-Bot.
Fetches detailed plot summaries from Wikipedia for top-rated sci-fi titles.

Usage:
    python data/ingest_wikipedia.py             # Fetch plots for top 500 titles
    python data/ingest_wikipedia.py --limit 100 # Fetch for top 100 only
"""
import argparse
import sqlite3
import sys
import os
import time
import re

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import DB_PATH
from data.setup_db import create_tables

try:
    import wikipediaapi
except ImportError:
    print("❌ Install wikipedia-api: pip install wikipedia-api")
    sys.exit(1)


def get_top_titles(conn: sqlite3.Connection, limit: int = 500) -> list:
    """Get top sci-fi movies and TV shows sorted by popularity/rating."""
    cursor = conn.cursor()
    titles = []

    # Top movies by vote count (most well-known)
    cursor.execute("""
        SELECT movie_id, 'movie' as type, title, release_year,
               COALESCE(vote_count, 0) as votes,
               COALESCE(imdb_rating, tmdb_rating, 0) as rating
        FROM movies
        WHERE plot_summary IS NOT NULL AND plot_summary != ''
          AND detailed_plot IS NULL
        ORDER BY votes DESC, rating DESC
        LIMIT ?
    """, (limit,))
    titles.extend(cursor.fetchall())

    # Top TV shows
    cursor.execute("""
        SELECT show_id, 'tv' as type, title, start_year,
               COALESCE(vote_count, 0) as votes,
               COALESCE(imdb_rating, tmdb_rating, 0) as rating
        FROM tv_shows
        WHERE plot_summary IS NOT NULL AND plot_summary != ''
          AND detailed_plot IS NULL
        ORDER BY votes DESC, rating DESC
        LIMIT ?
    """, (limit // 2,))
    titles.extend(cursor.fetchall())

    # Sort combined list by votes
    titles.sort(key=lambda x: x[4], reverse=True)
    return titles[:limit]


def clean_plot_text(text: str) -> str:
    """Clean Wikipedia plot text — remove citations, excess whitespace."""
    # Remove citation markers like [1], [2], etc.
    text = re.sub(r"\[\d+\]", "", text)
    # Remove double spaces
    text = re.sub(r"  +", " ", text)
    # Remove leading/trailing whitespace per line
    lines = [line.strip() for line in text.split("\n") if line.strip()]
    return "\n".join(lines)


def fetch_plot_from_wikipedia(wiki: wikipediaapi.Wikipedia,
                               title: str, year: int,
                               content_type: str = "movie") -> str | None:
    """Try to fetch the Plot section from a Wikipedia article."""
    # Try different title formats
    search_titles = [
        f"{title} ({year} film)" if content_type == "movie" else f"{title} (TV series)",
        f"{title} (film)",
        f"{title} ({year})",
        title,
    ]

    for search_title in search_titles:
        page = wiki.page(search_title)
        if not page.exists():
            continue

        # Look for Plot section
        sections = page.sections
        for section in sections:
            section_title = section.title.lower()
            if section_title in ("plot", "plot summary", "synopsis", "premise",
                                  "storyline", "plot synopsis"):
                plot_text = section.text.strip()
                if len(plot_text) > 100:  # meaningful content
                    return clean_plot_text(plot_text)

                # Check sub-sections
                for sub in section.sections:
                    sub_text = sub.text.strip()
                    if len(sub_text) > 100:
                        plot_text += "\n" + sub_text

                if len(plot_text) > 100:
                    return clean_plot_text(plot_text)

        # If no Plot section, try "Premise" or full summary (first 2000 chars)
        summary = page.summary
        if summary and len(summary) > 200:
            return clean_plot_text(summary[:2000])

    return None


def ingest_wikipedia_plots(conn: sqlite3.Connection, limit: int = 500):
    """Fetch and store Wikipedia plot summaries for top titles."""
    cursor = conn.cursor()

    print("📖 Fetching Wikipedia plot summaries...")

    titles = get_top_titles(conn, limit)
    if not titles:
        print("   ℹ️ No titles need Wikipedia plots (all already have detailed plots or no base data)")
        return

    print(f"   Found {len(titles)} titles to process")

    wiki = wikipediaapi.Wikipedia(
        user_agent="SciFiBot/1.0 (educational project)",
        language="en"
    )

    fetched = 0
    failed = 0

    for i, (item_id, item_type, title, year, votes, rating) in enumerate(titles):
        year = year or 0
        print(f"   [{i+1}/{len(titles)}] {title} ({year})...", end=" ")

        plot = fetch_plot_from_wikipedia(wiki, title, year,
                                          "movie" if item_type == "movie" else "tv")

        if plot:
            if item_type == "movie":
                cursor.execute(
                    "UPDATE movies SET detailed_plot = ? WHERE movie_id = ?",
                    (plot, item_id)
                )
            else:
                cursor.execute(
                    "UPDATE tv_shows SET detailed_plot = ? WHERE show_id = ?",
                    (plot, item_id)
                )
            fetched += 1
            print(f"✅ ({len(plot)} chars)")
        else:
            failed += 1
            print("❌ not found")

        # Commit every 10 titles
        if (i + 1) % 10 == 0:
            conn.commit()

        # Be nice to Wikipedia
        time.sleep(0.5)

    conn.commit()
    print(f"\n   ✅ Wikipedia ingestion complete:")
    print(f"      Plots fetched: {fetched}")
    print(f"      Not found:     {failed}")


def main():
    parser = argparse.ArgumentParser(description="Fetch Wikipedia plots for sci-fi titles")
    parser.add_argument("--limit", type=int, default=500,
                        help="Max number of titles to fetch (default: 500)")
    args = parser.parse_args()

    create_tables()

    print("=" * 60)
    print("🚀 SciFi-Bot Wikipedia Plot Ingestion")
    print("=" * 60)

    conn = sqlite3.connect(DB_PATH)
    try:
        ingest_wikipedia_plots(conn, limit=args.limit)
    except KeyboardInterrupt:
        print("\n\n⏸️ Interrupted. Progress has been saved.")
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    main()
