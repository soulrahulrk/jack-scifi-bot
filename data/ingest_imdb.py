"""
IMDB Data Ingestion Script for SciFi-Bot.
Parses IMDB's freely available TSV datasets to supplement TMDB data.

Downloads required files from https://datasets.imdbws.com/:
  - title.basics.tsv.gz   (~700 MB) — titles, genres, years, runtime
  - title.ratings.tsv.gz  (~20 MB)  — ratings and vote counts

Usage:
    python data/ingest_imdb.py              # Download and ingest
    python data/ingest_imdb.py --skip-download  # If files already downloaded
"""
import argparse
import gzip
import os
import sqlite3
import sys
import csv

import requests
from tqdm import tqdm

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import DB_PATH, DATA_DIR
from data.setup_db import create_tables


IMDB_BASE_URL = "https://datasets.imdbws.com"
IMDB_FILES = {
    "basics": "title.basics.tsv.gz",
    "ratings": "title.ratings.tsv.gz",
}


def download_file(url: str, dest: str):
    """Download a file with progress bar."""
    if os.path.exists(dest):
        print(f"   ℹ️ {os.path.basename(dest)} already exists, skipping download.")
        return

    print(f"   ⬇️ Downloading {os.path.basename(dest)}...")
    resp = requests.get(url, stream=True, timeout=30)
    resp.raise_for_status()
    total = int(resp.headers.get("content-length", 0))

    with open(dest, "wb") as f:
        with tqdm(total=total, unit="B", unit_scale=True, desc=f"   {os.path.basename(dest)}") as pbar:
            for chunk in resp.iter_content(chunk_size=8192):
                f.write(chunk)
                pbar.update(len(chunk))


def download_imdb_datasets():
    """Download IMDB TSV files."""
    imdb_dir = DATA_DIR / "imdb"
    imdb_dir.mkdir(parents=True, exist_ok=True)

    for key, filename in IMDB_FILES.items():
        url = f"{IMDB_BASE_URL}/{filename}"
        dest = imdb_dir / filename
        download_file(url, str(dest))

    return imdb_dir


def load_ratings(imdb_dir) -> dict:
    """Load ratings into a dict: tconst → (rating, votes)."""
    ratings_path = imdb_dir / IMDB_FILES["ratings"]
    ratings = {}

    print("   📊 Loading IMDB ratings...")
    with gzip.open(ratings_path, "rt", encoding="utf-8") as f:
        reader = csv.DictReader(f, delimiter="\t")
        for row in reader:
            tconst = row.get("tconst", "")
            try:
                rating = float(row.get("averageRating", 0))
                votes = int(row.get("numVotes", 0))
                ratings[tconst] = (rating, votes)
            except (ValueError, TypeError):
                continue

    print(f"   ✅ Loaded {len(ratings):,} ratings")
    return ratings


def ingest_imdb_data(conn: sqlite3.Connection, imdb_dir, ratings: dict):
    """Parse title.basics.tsv.gz and update/add sci-fi titles."""
    basics_path = imdb_dir / IMDB_FILES["basics"]
    cursor = conn.cursor()

    print("   🎬 Processing IMDB title basics (filtering for Sci-Fi)...")

    updated = 0
    added = 0
    total_scifi = 0

    with gzip.open(basics_path, "rt", encoding="utf-8") as f:
        reader = csv.DictReader(f, delimiter="\t")
        for row in reader:
            genres = row.get("genres", "")
            if "Sci-Fi" not in genres and "Science Fiction" not in genres:
                continue

            title_type = row.get("titleType", "")
            tconst = row.get("tconst", "")
            title = row.get("primaryTitle", "")
            original_title = row.get("originalTitle", "")
            start_year_str = row.get("startYear", "\\N")
            runtime_str = row.get("runtimeMinutes", "\\N")

            # Parse year
            try:
                start_year = int(start_year_str) if start_year_str != "\\N" else None
            except ValueError:
                start_year = None

            # Skip if after 2026
            if start_year and start_year > 2026:
                continue

            # Parse runtime
            try:
                runtime = int(runtime_str) if runtime_str != "\\N" else None
            except ValueError:
                runtime = None

            # Get IMDB rating
            imdb_rating, vote_count = ratings.get(tconst, (None, None))

            total_scifi += 1

            if title_type in ("movie", "tvMovie", "video"):
                # Check if movie exists (by title + year match)
                cursor.execute(
                    "SELECT movie_id, imdb_id, imdb_rating FROM movies WHERE title = ? AND release_year = ?",
                    (title, start_year)
                )
                existing = cursor.fetchone()

                if existing:
                    # Update IMDB data for existing movie
                    movie_id, existing_imdb, existing_rating = existing
                    if not existing_imdb or not existing_rating:
                        cursor.execute("""
                            UPDATE movies SET imdb_id = COALESCE(imdb_id, ?),
                            imdb_rating = COALESCE(imdb_rating, ?),
                            vote_count = COALESCE(vote_count, ?),
                            runtime_min = COALESCE(runtime_min, ?)
                            WHERE movie_id = ?
                        """, (tconst, imdb_rating, vote_count, runtime, movie_id))
                        updated += 1
                else:
                    # Add new movie not found in TMDB
                    cursor.execute("""
                        INSERT OR IGNORE INTO movies (
                            imdb_id, title, original_title, release_year,
                            runtime_min, imdb_rating, vote_count
                        ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """, (tconst, title, original_title, start_year,
                          runtime, imdb_rating, vote_count))
                    if cursor.rowcount > 0:
                        added += 1

            elif title_type in ("tvSeries", "tvMiniSeries"):
                # Check if TV show exists
                cursor.execute(
                    "SELECT show_id, imdb_id, imdb_rating FROM tv_shows WHERE title = ? AND start_year = ?",
                    (title, start_year)
                )
                existing = cursor.fetchone()

                if existing:
                    show_id, existing_imdb, existing_rating = existing
                    if not existing_imdb or not existing_rating:
                        cursor.execute("""
                            UPDATE tv_shows SET imdb_id = COALESCE(imdb_id, ?),
                            imdb_rating = COALESCE(imdb_rating, ?),
                            vote_count = COALESCE(vote_count, ?)
                            WHERE show_id = ?
                        """, (tconst, imdb_rating, vote_count, show_id))
                        updated += 1
                else:
                    end_year_str = row.get("endYear", "\\N")
                    try:
                        end_year = int(end_year_str) if end_year_str != "\\N" else None
                    except ValueError:
                        end_year = None

                    cursor.execute("""
                        INSERT OR IGNORE INTO tv_shows (
                            imdb_id, title, original_title, start_year, end_year,
                            imdb_rating, vote_count
                        ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """, (tconst, title, original_title, start_year, end_year,
                          imdb_rating, vote_count))
                    if cursor.rowcount > 0:
                        added += 1

            # Commit every 1000 rows
            if total_scifi % 1000 == 0:
                conn.commit()
                print(f"   Processed {total_scifi:,} sci-fi titles...", end="\r")

    conn.commit()
    print(f"\n   ✅ IMDB ingestion complete:")
    print(f"      Total sci-fi titles found: {total_scifi:,}")
    print(f"      Updated existing entries:  {updated:,}")
    print(f"      Added new entries:         {added:,}")


def main():
    parser = argparse.ArgumentParser(description="Ingest IMDB data for sci-fi titles")
    parser.add_argument("--skip-download", action="store_true",
                        help="Skip downloading if files exist")
    args = parser.parse_args()

    create_tables()

    print("=" * 60)
    print("🚀 SciFi-Bot IMDB Data Ingestion")
    print("=" * 60)

    imdb_dir = DATA_DIR / "imdb"

    if not args.skip_download:
        imdb_dir.mkdir(parents=True, exist_ok=True)
        download_imdb_datasets()
    else:
        if not (imdb_dir / IMDB_FILES["basics"]).exists():
            print("   ❌ IMDB files not found. Run without --skip-download first.")
            sys.exit(1)

    conn = sqlite3.connect(DB_PATH)

    try:
        ratings = load_ratings(imdb_dir)
        ingest_imdb_data(conn, imdb_dir, ratings)
    finally:
        # Summary
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM movies")
        movie_count = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM tv_shows")
        tv_count = cursor.fetchone()[0]

        print(f"\n📊 Database now has: {movie_count} movies, {tv_count} TV shows")
        conn.close()


if __name__ == "__main__":
    main()
