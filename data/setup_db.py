"""
Database schema setup for the SciFi-Bot SQLite database.
Run this once to create all tables.
"""
import sqlite3
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import DB_PATH, DATA_DIR


def create_tables(db_path=None):
    """Create all database tables."""
    if db_path is None:
        db_path = DB_PATH

    DATA_DIR.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # ── Movies table ───────────────────────────────────
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS movies (
        movie_id        INTEGER PRIMARY KEY,
        tmdb_id         INTEGER UNIQUE,
        imdb_id         TEXT,
        title           TEXT NOT NULL,
        original_title  TEXT,
        release_year    INTEGER,
        release_date    TEXT,
        plot_summary    TEXT,
        detailed_plot   TEXT,
        tagline         TEXT,
        runtime_min     INTEGER,
        imdb_rating     REAL,
        tmdb_rating     REAL,
        vote_count      INTEGER,
        popularity      REAL,
        language        TEXT,
        poster_path     TEXT,
        backdrop_path   TEXT,
        status          TEXT,
        budget          INTEGER,
        revenue         INTEGER
    )
    """)

    # ── TV Shows table ─────────────────────────────────
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS tv_shows (
        show_id         INTEGER PRIMARY KEY,
        tmdb_id         INTEGER UNIQUE,
        imdb_id         TEXT,
        title           TEXT NOT NULL,
        original_title  TEXT,
        start_year      INTEGER,
        end_year        INTEGER,
        first_air_date  TEXT,
        last_air_date   TEXT,
        plot_summary    TEXT,
        detailed_plot   TEXT,
        tagline         TEXT,
        total_seasons   INTEGER,
        total_episodes  INTEGER,
        episode_runtime INTEGER,
        imdb_rating     REAL,
        tmdb_rating     REAL,
        vote_count      INTEGER,
        popularity      REAL,
        language        TEXT,
        poster_path     TEXT,
        backdrop_path   TEXT,
        status          TEXT,
        network         TEXT
    )
    """)

    # ── Seasons table ──────────────────────────────────
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS seasons (
        season_id       INTEGER PRIMARY KEY AUTOINCREMENT,
        show_id         INTEGER NOT NULL,
        season_number   INTEGER,
        episode_count   INTEGER,
        overview        TEXT,
        air_date        TEXT,
        FOREIGN KEY (show_id) REFERENCES tv_shows(show_id)
    )
    """)

    # ── People table ───────────────────────────────────
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS people (
        person_id       INTEGER PRIMARY KEY,
        tmdb_id         INTEGER UNIQUE,
        name            TEXT NOT NULL,
        biography       TEXT,
        birth_date      TEXT,
        photo_path      TEXT
    )
    """)

    # ── Genres table ───────────────────────────────────
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS genres (
        genre_id        INTEGER PRIMARY KEY,
        genre_name      TEXT UNIQUE NOT NULL
    )
    """)

    # ── Keywords table ─────────────────────────────────
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS keywords (
        keyword_id      INTEGER PRIMARY KEY,
        keyword_name    TEXT UNIQUE NOT NULL
    )
    """)

    # ── Junction tables ────────────────────────────────
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS movie_cast (
        movie_id        INTEGER NOT NULL,
        person_id       INTEGER NOT NULL,
        character_name  TEXT,
        cast_order      INTEGER,
        PRIMARY KEY (movie_id, person_id, character_name),
        FOREIGN KEY (movie_id) REFERENCES movies(movie_id),
        FOREIGN KEY (person_id) REFERENCES people(person_id)
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS movie_crew (
        movie_id        INTEGER NOT NULL,
        person_id       INTEGER NOT NULL,
        role            TEXT NOT NULL,
        department      TEXT,
        PRIMARY KEY (movie_id, person_id, role),
        FOREIGN KEY (movie_id) REFERENCES movies(movie_id),
        FOREIGN KEY (person_id) REFERENCES people(person_id)
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS show_cast (
        show_id         INTEGER NOT NULL,
        person_id       INTEGER NOT NULL,
        character_name  TEXT,
        cast_order      INTEGER,
        PRIMARY KEY (show_id, person_id, character_name),
        FOREIGN KEY (show_id) REFERENCES tv_shows(show_id),
        FOREIGN KEY (person_id) REFERENCES people(person_id)
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS show_crew (
        show_id         INTEGER NOT NULL,
        person_id       INTEGER NOT NULL,
        role            TEXT NOT NULL,
        department      TEXT,
        PRIMARY KEY (show_id, person_id, role),
        FOREIGN KEY (show_id) REFERENCES tv_shows(show_id),
        FOREIGN KEY (person_id) REFERENCES people(person_id)
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS movie_genres (
        movie_id        INTEGER NOT NULL,
        genre_id        INTEGER NOT NULL,
        PRIMARY KEY (movie_id, genre_id),
        FOREIGN KEY (movie_id) REFERENCES movies(movie_id),
        FOREIGN KEY (genre_id) REFERENCES genres(genre_id)
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS show_genres (
        show_id         INTEGER NOT NULL,
        genre_id        INTEGER NOT NULL,
        PRIMARY KEY (show_id, genre_id),
        FOREIGN KEY (show_id) REFERENCES tv_shows(show_id),
        FOREIGN KEY (genre_id) REFERENCES genres(genre_id)
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS movie_keywords (
        movie_id        INTEGER NOT NULL,
        keyword_id      INTEGER NOT NULL,
        PRIMARY KEY (movie_id, keyword_id),
        FOREIGN KEY (movie_id) REFERENCES movies(movie_id),
        FOREIGN KEY (keyword_id) REFERENCES keywords(keyword_id)
    )
    """)

    # ── Indexes for faster queries ─────────────────────
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_movies_title ON movies(title)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_movies_year ON movies(release_year)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_shows_title ON tv_shows(title)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_shows_year ON tv_shows(start_year)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_people_name ON people(name)")

    # ── Ingestion tracking ─────────────────────────────
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS ingestion_log (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        source          TEXT NOT NULL,
        last_page       INTEGER DEFAULT 0,
        total_pages     INTEGER DEFAULT 0,
        items_ingested  INTEGER DEFAULT 0,
        completed       INTEGER DEFAULT 0,
        updated_at      TEXT DEFAULT CURRENT_TIMESTAMP
    )
    """)

    conn.commit()
    conn.close()
    print(f"✅ Database created at: {db_path}")
    print("   Tables: movies, tv_shows, seasons, people, genres, keywords,")
    print("           movie_cast, movie_crew, show_cast, show_crew,")
    print("           movie_genres, show_genres, movie_keywords, ingestion_log")


if __name__ == "__main__":
    create_tables()
