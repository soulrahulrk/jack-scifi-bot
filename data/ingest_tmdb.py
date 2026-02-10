"""
TMDB Data Ingestion Script for SciFi-Bot.
Fetches sci-fi movies and TV shows from The Movie Database API.

Usage:
    python data/ingest_tmdb.py              # Ingest both movies and TV shows
    python data/ingest_tmdb.py --movies     # Ingest movies only
    python data/ingest_tmdb.py --tv         # Ingest TV shows only
    python data/ingest_tmdb.py --resume     # Resume from last checkpoint

Requires TMDB_API_KEY in .env file.
Get a free API key at: https://www.themoviedb.org/settings/api
"""
import argparse
import sqlite3
import sys
import os
import time

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import (
    TMDB_API_KEY, TMDB_BASE_URL, DB_PATH,
    TMDB_SCIFI_MOVIE_GENRE, TMDB_SCIFI_TV_GENRE
)
from data.setup_db import create_tables


# ── TMDB API Helpers ───────────────────────────────────

class TMDBClient:
    """Simple TMDB API client with rate limiting."""

    def __init__(self, api_key: str):
        if not api_key or api_key == "your_tmdb_api_key_here":
            print("❌ ERROR: TMDB API key not set!")
            print("   1. Go to https://www.themoviedb.org/settings/api")
            print("   2. Create a free account and get an API key")
            print("   3. Set TMDB_API_KEY=your_key in the .env file")
            sys.exit(1)

        self.api_key = api_key
        self.base_url = TMDB_BASE_URL
        self.session = requests.Session()
        self.session.params = {"api_key": self.api_key}
        self._request_count = 0

    def _rate_limit(self):
        """Respect TMDB's 40 req/sec limit."""
        self._request_count += 1
        if self._request_count % 35 == 0:
            time.sleep(1.0)
        else:
            time.sleep(0.05)

    def get(self, endpoint: str, params: dict = None) -> dict | None:
        """Make a GET request to the TMDB API."""
        url = f"{self.base_url}{endpoint}"
        self._rate_limit()
        try:
            resp = self.session.get(url, params=params, timeout=15)
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException as e:
            print(f"   ⚠️ API error for {endpoint}: {e}")
            return None

    def discover_movies(self, page: int = 1) -> dict | None:
        """Discover sci-fi movies."""
        return self.get("/discover/movie", {
            "with_genres": TMDB_SCIFI_MOVIE_GENRE,
            "primary_release_date.lte": "2026-12-31",
            "sort_by": "popularity.desc",
            "page": page,
            "include_adult": "false",
        })

    def discover_tv(self, page: int = 1) -> dict | None:
        """Discover sci-fi TV shows."""
        return self.get("/discover/tv", {
            "with_genres": TMDB_SCIFI_TV_GENRE,
            "first_air_date.lte": "2026-12-31",
            "sort_by": "popularity.desc",
            "page": page,
            "include_adult": "false",
        })

    def movie_details(self, movie_id: int) -> dict | None:
        """Get detailed movie info with credits and keywords."""
        return self.get(f"/movie/{movie_id}", {
            "append_to_response": "credits,keywords",
        })

    def tv_details(self, tv_id: int) -> dict | None:
        """Get detailed TV show info with credits and keywords."""
        return self.get(f"/tv/{tv_id}", {
            "append_to_response": "credits,keywords",
        })


# ── Database Helpers ───────────────────────────────────

def upsert_person(cursor: sqlite3.Cursor, person_data: dict) -> int:
    """Insert or update a person, return person_id."""
    tmdb_id = person_data.get("id")
    name = person_data.get("name", "Unknown")
    photo = person_data.get("profile_path")

    cursor.execute(
        "INSERT OR IGNORE INTO people (tmdb_id, name, photo_path) VALUES (?, ?, ?)",
        (tmdb_id, name, photo)
    )
    cursor.execute("SELECT person_id FROM people WHERE tmdb_id = ?", (tmdb_id,))
    row = cursor.fetchone()
    return row[0] if row else None


def upsert_genre(cursor: sqlite3.Cursor, genre_id: int, genre_name: str):
    """Insert or ignore a genre."""
    cursor.execute(
        "INSERT OR IGNORE INTO genres (genre_id, genre_name) VALUES (?, ?)",
        (genre_id, genre_name)
    )


def upsert_keyword(cursor: sqlite3.Cursor, keyword_id: int, keyword_name: str):
    """Insert or ignore a keyword."""
    cursor.execute(
        "INSERT OR IGNORE INTO keywords (keyword_id, keyword_name) VALUES (?, ?)",
        (keyword_id, keyword_name)
    )


def get_ingestion_progress(cursor: sqlite3.Cursor, source: str) -> tuple:
    """Get last ingested page for a source."""
    cursor.execute(
        "SELECT last_page, total_pages, items_ingested, completed FROM ingestion_log WHERE source = ?",
        (source,)
    )
    row = cursor.fetchone()
    if row:
        return row  # (last_page, total_pages, items_ingested, completed)
    return (0, 0, 0, 0)


def update_ingestion_progress(cursor: sqlite3.Cursor, source: str,
                               last_page: int, total_pages: int,
                               items_ingested: int, completed: int = 0):
    """Update ingestion progress for resume support."""
    cursor.execute("""
        INSERT INTO ingestion_log (source, last_page, total_pages, items_ingested, completed, updated_at)
        VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(source) DO UPDATE SET
            last_page = excluded.last_page,
            total_pages = excluded.total_pages,
            items_ingested = excluded.items_ingested,
            completed = excluded.completed,
            updated_at = CURRENT_TIMESTAMP
    """, (source, last_page, total_pages, items_ingested, completed))


# Fix ON CONFLICT — ingestion_log.source isn't unique by default
# We'll handle it with a check instead
def save_progress(conn: sqlite3.Connection, source: str,
                  last_page: int, total_pages: int,
                  items_ingested: int, completed: int = 0):
    """Save progress with proper upsert logic."""
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM ingestion_log WHERE source = ?", (source,))
    row = cursor.fetchone()
    if row:
        cursor.execute("""
            UPDATE ingestion_log SET last_page=?, total_pages=?, items_ingested=?,
            completed=?, updated_at=CURRENT_TIMESTAMP WHERE source=?
        """, (last_page, total_pages, items_ingested, completed, source))
    else:
        cursor.execute("""
            INSERT INTO ingestion_log (source, last_page, total_pages, items_ingested, completed)
            VALUES (?, ?, ?, ?, ?)
        """, (source, last_page, total_pages, items_ingested, completed))
    conn.commit()


# ── Movie Ingestion ───────────────────────────────────

def ingest_movie_details(client: TMDBClient, cursor: sqlite3.Cursor,
                          tmdb_id: int) -> bool:
    """Fetch and store detailed info for a single movie."""
    details = client.movie_details(tmdb_id)
    if not details:
        return False

    # Extract basic info
    title = details.get("title", "Unknown")
    release_date = details.get("release_date", "")
    release_year = int(release_date[:4]) if release_date and len(release_date) >= 4 else None

    cursor.execute("""
        INSERT OR REPLACE INTO movies (
            tmdb_id, imdb_id, title, original_title, release_year, release_date,
            plot_summary, tagline, runtime_min, tmdb_rating, vote_count,
            popularity, language, poster_path, backdrop_path, status, budget, revenue
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        tmdb_id,
        details.get("imdb_id"),
        title,
        details.get("original_title"),
        release_year,
        release_date,
        details.get("overview"),
        details.get("tagline"),
        details.get("runtime"),
        details.get("vote_average"),
        details.get("vote_count"),
        details.get("popularity"),
        details.get("original_language"),
        details.get("poster_path"),
        details.get("backdrop_path"),
        details.get("status"),
        details.get("budget"),
        details.get("revenue"),
    ))

    # Get the movie_id
    cursor.execute("SELECT movie_id FROM movies WHERE tmdb_id = ?", (tmdb_id,))
    movie_row = cursor.fetchone()
    if not movie_row:
        return False
    movie_id = movie_row[0]

    # Genres
    for genre in details.get("genres", []):
        upsert_genre(cursor, genre["id"], genre["name"])
        cursor.execute(
            "INSERT OR IGNORE INTO movie_genres (movie_id, genre_id) VALUES (?, ?)",
            (movie_id, genre["id"])
        )

    # Keywords
    keywords_data = details.get("keywords", {})
    for kw in keywords_data.get("keywords", []):
        upsert_keyword(cursor, kw["id"], kw["name"])
        cursor.execute(
            "INSERT OR IGNORE INTO movie_keywords (movie_id, keyword_id) VALUES (?, ?)",
            (movie_id, kw["id"])
        )

    # Cast (top 10)
    credits = details.get("credits", {})
    for i, actor in enumerate(credits.get("cast", [])[:10]):
        person_id = upsert_person(cursor, actor)
        if person_id:
            cursor.execute("""
                INSERT OR IGNORE INTO movie_cast (movie_id, person_id, character_name, cast_order)
                VALUES (?, ?, ?, ?)
            """, (movie_id, person_id, actor.get("character"), i))

    # Crew (directors and writers)
    for crew_member in credits.get("crew", []):
        job = crew_member.get("job", "")
        if job in ("Director", "Writer", "Screenplay", "Story"):
            person_id = upsert_person(cursor, crew_member)
            if person_id:
                cursor.execute("""
                    INSERT OR IGNORE INTO movie_crew (movie_id, person_id, role, department)
                    VALUES (?, ?, ?, ?)
                """, (movie_id, person_id, job, crew_member.get("department")))

    return True


def ingest_movies(client: TMDBClient, conn: sqlite3.Connection, resume: bool = False):
    """Ingest all sci-fi movies from TMDB."""
    cursor = conn.cursor()
    source = "tmdb_movies"

    start_page = 1
    total_ingested = 0
    if resume:
        progress = get_ingestion_progress(cursor, source)
        if progress[3] == 1:  # completed
            print("   ℹ️ Movie ingestion already completed. Use without --resume to re-ingest.")
            return
        if progress[0] > 0:
            start_page = progress[0] + 1
            total_ingested = progress[2]
            print(f"   📌 Resuming from page {start_page} ({total_ingested} movies already ingested)")

    print("\n🎬 Discovering sci-fi movies from TMDB...")

    # Get first page to know total pages
    first_result = client.discover_movies(page=start_page)
    if not first_result:
        print("   ❌ Failed to fetch movie list from TMDB")
        return

    total_pages = min(first_result.get("total_pages", 1), 500)  # TMDB caps at 500
    total_results = first_result.get("total_results", 0)
    print(f"   Found {total_results} sci-fi movies across {total_pages} pages")

    for page in range(start_page, total_pages + 1):
        if page == start_page:
            page_data = first_result
        else:
            page_data = client.discover_movies(page=page)

        if not page_data:
            print(f"   ⚠️ Failed to fetch page {page}, retrying...")
            time.sleep(2)
            page_data = client.discover_movies(page=page)
            if not page_data:
                continue

        movies = page_data.get("results", [])
        for movie in movies:
            tmdb_id = movie.get("id")
            if tmdb_id:
                success = ingest_movie_details(client, cursor, tmdb_id)
                if success:
                    total_ingested += 1

        # Commit and save progress every page
        conn.commit()
        save_progress(conn, source, page, total_pages, total_ingested)

        print(f"   📄 Page {page}/{total_pages} — {total_ingested} movies ingested", end="\r")

    save_progress(conn, source, total_pages, total_pages, total_ingested, completed=1)
    print(f"\n   ✅ Movie ingestion complete: {total_ingested} movies")


# ── TV Show Ingestion ─────────────────────────────────

def ingest_tv_details(client: TMDBClient, cursor: sqlite3.Cursor,
                       tmdb_id: int) -> bool:
    """Fetch and store detailed info for a single TV show."""
    details = client.tv_details(tmdb_id)
    if not details:
        return False

    title = details.get("name", "Unknown")
    first_air = details.get("first_air_date", "")
    last_air = details.get("last_air_date", "")
    start_year = int(first_air[:4]) if first_air and len(first_air) >= 4 else None
    end_year = int(last_air[:4]) if last_air and len(last_air) >= 4 else None

    # Network
    networks = details.get("networks", [])
    network_name = networks[0]["name"] if networks else None

    cursor.execute("""
        INSERT OR REPLACE INTO tv_shows (
            tmdb_id, title, original_title, start_year, end_year,
            first_air_date, last_air_date, plot_summary, tagline,
            total_seasons, total_episodes, episode_runtime,
            tmdb_rating, vote_count, popularity, language,
            poster_path, backdrop_path, status, network
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        tmdb_id,
        title,
        details.get("original_name"),
        start_year,
        end_year,
        first_air,
        last_air,
        details.get("overview"),
        details.get("tagline"),
        details.get("number_of_seasons"),
        details.get("number_of_episodes"),
        details.get("episode_run_time", [None])[0] if details.get("episode_run_time") else None,
        details.get("vote_average"),
        details.get("vote_count"),
        details.get("popularity"),
        details.get("original_language"),
        details.get("poster_path"),
        details.get("backdrop_path"),
        details.get("status"),
        network_name,
    ))

    # Get show_id
    cursor.execute("SELECT show_id FROM tv_shows WHERE tmdb_id = ?", (tmdb_id,))
    show_row = cursor.fetchone()
    if not show_row:
        return False
    show_id = show_row[0]

    # Genres
    for genre in details.get("genres", []):
        upsert_genre(cursor, genre["id"], genre["name"])
        cursor.execute(
            "INSERT OR IGNORE INTO show_genres (show_id, genre_id) VALUES (?, ?)",
            (show_id, genre["id"])
        )

    # Seasons
    for season in details.get("seasons", []):
        cursor.execute("""
            INSERT OR REPLACE INTO seasons (show_id, season_number, episode_count, overview, air_date)
            VALUES (?, ?, ?, ?, ?)
        """, (
            show_id,
            season.get("season_number"),
            season.get("episode_count"),
            season.get("overview"),
            season.get("air_date"),
        ))

    # Cast (top 10)
    credits = details.get("credits", {})
    for i, actor in enumerate(credits.get("cast", [])[:10]):
        person_id = upsert_person(cursor, actor)
        if person_id:
            cursor.execute("""
                INSERT OR IGNORE INTO show_cast (show_id, person_id, character_name, cast_order)
                VALUES (?, ?, ?, ?)
            """, (show_id, person_id, actor.get("character"), i))

    # Crew (creators, directors)
    for crew_member in credits.get("crew", []):
        job = crew_member.get("job", "")
        if job in ("Director", "Writer", "Creator", "Executive Producer", "Showrunner"):
            person_id = upsert_person(cursor, crew_member)
            if person_id:
                cursor.execute("""
                    INSERT OR IGNORE INTO show_crew (show_id, person_id, role, department)
                    VALUES (?, ?, ?, ?)
                """, (show_id, person_id, job, crew_member.get("department")))

    # Also add creators specifically
    for creator in details.get("created_by", []):
        person_id = upsert_person(cursor, creator)
        if person_id:
            cursor.execute("""
                INSERT OR IGNORE INTO show_crew (show_id, person_id, role, department)
                VALUES (?, ?, ?, ?)
            """, (show_id, person_id, "Creator", "Writing"))

    return True


def ingest_tv_shows(client: TMDBClient, conn: sqlite3.Connection, resume: bool = False):
    """Ingest all sci-fi TV shows from TMDB."""
    cursor = conn.cursor()
    source = "tmdb_tv"

    start_page = 1
    total_ingested = 0
    if resume:
        progress = get_ingestion_progress(cursor, source)
        if progress[3] == 1:
            print("   ℹ️ TV show ingestion already completed. Use without --resume to re-ingest.")
            return
        if progress[0] > 0:
            start_page = progress[0] + 1
            total_ingested = progress[2]
            print(f"   📌 Resuming from page {start_page} ({total_ingested} shows already ingested)")

    print("\n📺 Discovering sci-fi TV shows from TMDB...")

    first_result = client.discover_tv(page=start_page)
    if not first_result:
        print("   ❌ Failed to fetch TV show list from TMDB")
        return

    total_pages = min(first_result.get("total_pages", 1), 500)
    total_results = first_result.get("total_results", 0)
    print(f"   Found {total_results} sci-fi TV shows across {total_pages} pages")

    for page in range(start_page, total_pages + 1):
        if page == start_page:
            page_data = first_result
        else:
            page_data = client.discover_tv(page=page)

        if not page_data:
            time.sleep(2)
            page_data = client.discover_tv(page=page)
            if not page_data:
                continue

        shows = page_data.get("results", [])
        for show in shows:
            tmdb_id = show.get("id")
            if tmdb_id:
                success = ingest_tv_details(client, cursor, tmdb_id)
                if success:
                    total_ingested += 1

        conn.commit()
        save_progress(conn, source, page, total_pages, total_ingested)

        print(f"   📄 Page {page}/{total_pages} — {total_ingested} shows ingested", end="\r")

    save_progress(conn, source, total_pages, total_pages, total_ingested, completed=1)
    print(f"\n   ✅ TV show ingestion complete: {total_ingested} shows")


# ── Main ──────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Ingest sci-fi data from TMDB")
    parser.add_argument("--movies", action="store_true", help="Ingest movies only")
    parser.add_argument("--tv", action="store_true", help="Ingest TV shows only")
    parser.add_argument("--resume", action="store_true", help="Resume from last checkpoint")
    args = parser.parse_args()

    # Default: ingest both
    do_movies = args.movies or (not args.movies and not args.tv)
    do_tv = args.tv or (not args.movies and not args.tv)

    # Setup
    create_tables()
    client = TMDBClient(TMDB_API_KEY)
    conn = sqlite3.connect(DB_PATH)

    print("=" * 60)
    print("🚀 SciFi-Bot TMDB Data Ingestion")
    print("=" * 60)

    try:
        if do_movies:
            ingest_movies(client, conn, resume=args.resume)
        if do_tv:
            ingest_tv_shows(client, conn, resume=args.resume)
    except KeyboardInterrupt:
        print("\n\n⏸️ Ingestion paused. Run with --resume to continue.")
        conn.commit()
    finally:
        # Print summary
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM movies")
        movie_count = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM tv_shows")
        tv_count = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM people")
        people_count = cursor.fetchone()[0]

        print("\n" + "=" * 60)
        print("📊 Database Summary:")
        print(f"   🎬 Movies:     {movie_count}")
        print(f"   📺 TV Shows:   {tv_count}")
        print(f"   👤 People:     {people_count}")
        print(f"   💾 Database:   {DB_PATH}")
        print("=" * 60)

        conn.close()


if __name__ == "__main__":
    main()
