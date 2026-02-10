"""
Build SEMANTIC text chunks from the SQLite database.
Each movie/show generates MULTIPLE focused chunks for better retrieval.

Chunk Types (V2 - Semantic Chunking):
- metadata: Title, year, director, cast (for "who directed X" queries)
- genre: Genres, keywords, themes (for "movies like X" queries)  
- plot_short: 3-5 sentence plot summary (for quick overviews)
- plot_long: Full detailed plot (for deep plot questions)
- reception: Rating summary (for "is X good" queries)

Why semantic chunking?
- Single-chunk approach mixes metadata with plot, causing retrieval noise
- Typed chunks allow biasing retrieval toward specific query intents
- Smaller, focused chunks improve embedding quality
- Reception chunks enable rating-based recommendations

Usage:
    python data/build_chunks.py
"""
import json
import sqlite3
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import DB_PATH, DATA_DIR
from data.setup_db import create_tables


# ── Chunk Type Weights ─────────────────────────────────
# Used during retrieval to bias certain chunk types higher
CHUNK_TYPE_WEIGHTS = {
    "metadata": 1.2,      # Boost: essential for factual queries
    "genre": 1.1,         # Boost: important for recommendations
    "plot_short": 1.0,    # Neutral
    "plot_long": 0.9,     # Slight penalty: can be noisy
    "reception": 1.0,     # Neutral
}


def get_movie_cast(cursor: sqlite3.Cursor, movie_id: int) -> list:
    """Get cast for a movie."""
    cursor.execute("""
        SELECT p.name, mc.character_name
        FROM movie_cast mc
        JOIN people p ON mc.person_id = p.person_id
        WHERE mc.movie_id = ?
        ORDER BY mc.cast_order
        LIMIT 10
    """, (movie_id,))
    return cursor.fetchall()


def get_movie_crew(cursor: sqlite3.Cursor, movie_id: int) -> dict:
    """Get crew grouped by role."""
    cursor.execute("""
        SELECT p.name, mcr.role
        FROM movie_crew mcr
        JOIN people p ON mcr.person_id = p.person_id
        WHERE mcr.movie_id = ?
    """, (movie_id,))

    crew = {}
    for name, role in cursor.fetchall():
        crew.setdefault(role, []).append(name)
    return crew


def get_movie_genres(cursor: sqlite3.Cursor, movie_id: int) -> list:
    """Get genre names for a movie."""
    cursor.execute("""
        SELECT g.genre_name
        FROM movie_genres mg
        JOIN genres g ON mg.genre_id = g.genre_id
        WHERE mg.movie_id = ?
    """, (movie_id,))
    return [row[0] for row in cursor.fetchall()]


def get_movie_keywords(cursor: sqlite3.Cursor, movie_id: int) -> list:
    """Get keywords for a movie."""
    cursor.execute("""
        SELECT k.keyword_name
        FROM movie_keywords mk
        JOIN keywords k ON mk.keyword_id = k.keyword_id
        WHERE mk.movie_id = ?
    """, (movie_id,))
    return [row[0] for row in cursor.fetchall()]


def get_show_cast(cursor: sqlite3.Cursor, show_id: int) -> list:
    """Get cast for a TV show."""
    cursor.execute("""
        SELECT p.name, sc.character_name
        FROM show_cast sc
        JOIN people p ON sc.person_id = p.person_id
        WHERE sc.show_id = ?
        ORDER BY sc.cast_order
        LIMIT 10
    """, (show_id,))
    return cursor.fetchall()


def get_show_crew(cursor: sqlite3.Cursor, show_id: int) -> dict:
    """Get crew grouped by role for a TV show."""
    cursor.execute("""
        SELECT p.name, scr.role
        FROM show_crew scr
        JOIN people p ON scr.person_id = p.person_id
        WHERE scr.show_id = ?
    """, (show_id,))

    crew = {}
    for name, role in cursor.fetchall():
        crew.setdefault(role, []).append(name)
    return crew


def get_show_genres(cursor: sqlite3.Cursor, show_id: int) -> list:
    """Get genre names for a TV show."""
    cursor.execute("""
        SELECT g.genre_name
        FROM show_genres sg
        JOIN genres g ON sg.genre_id = g.genre_id
        WHERE sg.show_id = ?
    """, (show_id,))
    return [row[0] for row in cursor.fetchall()]


def get_show_seasons(cursor: sqlite3.Cursor, show_id: int) -> list:
    """Get season info for a TV show."""
    cursor.execute("""
        SELECT season_number, episode_count, overview, air_date
        FROM seasons WHERE show_id = ?
        ORDER BY season_number
    """, (show_id,))
    return cursor.fetchall()


def generate_reception_summary(imdb_rating: float, tmdb_rating: float, 
                                vote_count: int, title: str) -> str:
    """
    Generate a deterministic reception summary from ratings.
    
    NO LLM usage — purely rule-based to avoid hallucination.
    Uses rating thresholds and vote counts to categorize reception.
    """
    if not imdb_rating and not tmdb_rating:
        return ""
    
    # Use IMDB as primary, TMDB as fallback
    rating = imdb_rating or tmdb_rating
    
    # Rating categories (based on typical IMDB distribution)
    if rating >= 8.0:
        reception = "Critically acclaimed"
        praise = "exceptional storytelling, direction, and performances"
    elif rating >= 7.5:
        reception = "Very well received"
        praise = "strong performances and compelling narrative"
    elif rating >= 7.0:
        reception = "Generally well received"
        praise = "solid entertainment value"
    elif rating >= 6.0:
        reception = "Mixed reception"
        praise = "some interesting elements"
    elif rating >= 5.0:
        reception = "Below average reception"
        praise = "limited appeal"
    else:
        reception = "Poorly received"
        praise = "significant issues noted by viewers"
    
    # Vote count context
    if vote_count and vote_count > 100000:
        engagement = "very high audience engagement"
    elif vote_count and vote_count > 50000:
        engagement = "strong audience engagement"
    elif vote_count and vote_count > 10000:
        engagement = "moderate audience engagement"
    elif vote_count and vote_count > 1000:
        engagement = "some audience attention"
    else:
        engagement = "limited audience data"
    
    parts = [f"{title}: {reception}."]
    if vote_count:
        parts.append(f"{engagement} ({vote_count:,} votes).")
    parts.append(f"Notable for {praise}.")
    
    if imdb_rating:
        parts.append(f"IMDB: {imdb_rating}/10.")
    if tmdb_rating:
        parts.append(f"TMDB: {tmdb_rating}/10.")
    
    return " ".join(parts)


def truncate_to_sentences(text: str, max_sentences: int = 4) -> str:
    """Truncate text to approximately N sentences."""
    if not text:
        return ""
    
    # Simple sentence splitting (handles . ! ?)
    import re
    sentences = re.split(r'(?<=[.!?])\s+', text.strip())
    
    if len(sentences) <= max_sentences:
        return text.strip()
    
    return ' '.join(sentences[:max_sentences])


def build_movie_chunks(cursor: sqlite3.Cursor, movie: tuple) -> list[dict]:
    """
    Build multiple semantic chunks for a single movie.
    
    Returns list of chunks, each with:
    - chunk_id: unique identifier (e.g., "movie_123_metadata")
    - chunk_type: one of metadata, genre, plot_short, plot_long, reception
    - source_type: "movie"
    - source_id: movie_id
    - title: movie title
    - year: release year
    - text: the chunk content
    """
    (movie_id, tmdb_id, imdb_id, title, release_year, release_date,
     plot_summary, detailed_plot, tagline, runtime_min,
     imdb_rating, tmdb_rating, vote_count, popularity,
     language, poster_path) = movie

    cast = get_movie_cast(cursor, movie_id)
    crew = get_movie_crew(cursor, movie_id)
    genres = get_movie_genres(cursor, movie_id)
    keywords = get_movie_keywords(cursor, movie_id)

    chunks = []
    base_info = {
        "source_type": "movie",
        "source_id": movie_id,
        "title": title,
        "year": release_year,
    }

    # ── CHUNK 1: Metadata (factual info) ───────────────
    meta_lines = [f"{title} ({release_year or 'Unknown year'}) - Movie"]
    
    directors = crew.get("Director", [])
    writers = crew.get("Writer", []) + crew.get("Screenplay", [])
    
    if directors:
        meta_lines.append(f"Directed by: {', '.join(directors)}")
    if writers:
        meta_lines.append(f"Written by: {', '.join(list(set(writers))[:3])}")
    if cast:
        cast_strs = [f"{name} as {char}" if char else name for name, char in cast[:5]]
        meta_lines.append(f"Starring: {', '.join(cast_strs)}")
    if runtime_min:
        meta_lines.append(f"Runtime: {runtime_min} minutes")
    if language:
        meta_lines.append(f"Language: {language}")
    if tagline:
        meta_lines.append(f"Tagline: \"{tagline}\"")
    
    chunks.append({
        **base_info,
        "chunk_id": f"movie_{movie_id}_metadata",
        "chunk_type": "metadata",
        "text": "\n".join(meta_lines),
    })

    # ── CHUNK 2: Genre & Themes ────────────────────────
    if genres or keywords:
        genre_lines = [f"{title} ({release_year}) - Genres & Themes"]
        if genres:
            genre_lines.append(f"Genres: {', '.join(genres)}")
        if keywords:
            genre_lines.append(f"Themes/Keywords: {', '.join(keywords[:15])}")
        
        chunks.append({
            **base_info,
            "chunk_id": f"movie_{movie_id}_genre",
            "chunk_type": "genre",
            "text": "\n".join(genre_lines),
        })

    # ── CHUNK 3: Short Plot (overview) ─────────────────
    short_plot = plot_summary or truncate_to_sentences(detailed_plot, 4)
    if short_plot and len(short_plot) > 30:
        plot_short_lines = [f"{title} ({release_year}) - Plot Overview"]
        plot_short_lines.append(short_plot)
        
        chunks.append({
            **base_info,
            "chunk_id": f"movie_{movie_id}_plot_short",
            "chunk_type": "plot_short",
            "text": "\n".join(plot_short_lines),
        })

    # ── CHUNK 4: Detailed Plot (full) ──────────────────
    if detailed_plot and len(detailed_plot) > 200:
        plot_long_lines = [f"{title} ({release_year}) - Detailed Plot"]
        plot_long_lines.append(detailed_plot)
        
        chunks.append({
            **base_info,
            "chunk_id": f"movie_{movie_id}_plot_long",
            "chunk_type": "plot_long",
            "text": "\n".join(plot_long_lines),
        })

    # ── CHUNK 5: Reception Summary ─────────────────────
    reception = generate_reception_summary(imdb_rating, tmdb_rating, vote_count, title)
    if reception:
        chunks.append({
            **base_info,
            "chunk_id": f"movie_{movie_id}_reception",
            "chunk_type": "reception",
            "text": reception,
        })

    return chunks


def build_show_chunks(cursor: sqlite3.Cursor, show: tuple) -> list[dict]:
    """
    Build multiple semantic chunks for a single TV show.
    
    Returns list of chunks with same structure as build_movie_chunks.
    """
    (show_id, tmdb_id, imdb_id, title, start_year, end_year,
     first_air_date, plot_summary, detailed_plot, tagline,
     total_seasons, total_episodes, episode_runtime,
     imdb_rating, tmdb_rating, vote_count, popularity,
     language, poster_path, status, network) = show

    cast = get_show_cast(cursor, show_id)
    crew = get_show_crew(cursor, show_id)
    genres = get_show_genres(cursor, show_id)
    seasons = get_show_seasons(cursor, show_id)

    chunks = []
    
    # Year string formatting
    year_str = str(start_year or "?")
    if end_year and end_year != start_year:
        year_str += f"–{end_year}"
    elif status and status.lower() in ("returning series", "in production"):
        year_str += "–present"
    
    base_info = {
        "source_type": "tv_show",
        "source_id": show_id,
        "title": title,
        "year": start_year,
    }

    # ── CHUNK 1: Metadata ──────────────────────────────
    meta_lines = [f"{title} ({year_str}) - TV Series"]
    
    creators = crew.get("Creator", [])
    showrunners = crew.get("Showrunner", [])
    
    if creators:
        meta_lines.append(f"Created by: {', '.join(creators)}")
    if showrunners:
        meta_lines.append(f"Showrunner: {', '.join(showrunners)}")
    if cast:
        cast_strs = [f"{name} as {char}" if char else name for name, char in cast[:5]]
        meta_lines.append(f"Starring: {', '.join(cast_strs)}")
    if status:
        meta_lines.append(f"Status: {status}")
    if network:
        meta_lines.append(f"Network: {network}")
    if total_seasons:
        meta_lines.append(f"Seasons: {total_seasons} ({total_episodes or '?'} episodes)")
    if episode_runtime:
        meta_lines.append(f"Episode Runtime: {episode_runtime} min")
    if tagline:
        meta_lines.append(f"Tagline: \"{tagline}\"")
    
    chunks.append({
        **base_info,
        "chunk_id": f"show_{show_id}_metadata",
        "chunk_type": "metadata",
        "text": "\n".join(meta_lines),
    })

    # ── CHUNK 2: Genre & Themes ────────────────────────
    if genres:
        genre_lines = [f"{title} ({year_str}) - Genres & Themes"]
        genre_lines.append(f"Genres: {', '.join(genres)}")
        
        chunks.append({
            **base_info,
            "chunk_id": f"show_{show_id}_genre",
            "chunk_type": "genre",
            "text": "\n".join(genre_lines),
        })

    # ── CHUNK 3: Short Plot ────────────────────────────
    short_plot = plot_summary or truncate_to_sentences(detailed_plot, 4)
    if short_plot and len(short_plot) > 30:
        plot_short_lines = [f"{title} ({year_str}) - Plot Overview"]
        plot_short_lines.append(short_plot)
        
        chunks.append({
            **base_info,
            "chunk_id": f"show_{show_id}_plot_short",
            "chunk_type": "plot_short",
            "text": "\n".join(plot_short_lines),
        })

    # ── CHUNK 4: Detailed Plot ─────────────────────────
    if detailed_plot and len(detailed_plot) > 200:
        plot_long_lines = [f"{title} ({year_str}) - Detailed Plot"]
        plot_long_lines.append(detailed_plot)
        
        chunks.append({
            **base_info,
            "chunk_id": f"show_{show_id}_plot_long",
            "chunk_type": "plot_long",
            "text": "\n".join(plot_long_lines),
        })

    # ── CHUNK 5: Reception ─────────────────────────────
    reception = generate_reception_summary(imdb_rating, tmdb_rating, vote_count, title)
    if reception:
        chunks.append({
            **base_info,
            "chunk_id": f"show_{show_id}_reception",
            "chunk_type": "reception",
            "text": reception,
        })

    return chunks


def build_all_chunks(db_path=None) -> list:
    """Build semantic chunks for all movies and TV shows."""
    if db_path is None:
        db_path = DB_PATH

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    chunks = []
    chunk_type_counts = {}

    # ── Movies ─────────────────────────────────────────
    print("   🎬 Building movie chunks (semantic V2)...")
    cursor.execute("""
        SELECT movie_id, tmdb_id, imdb_id, title, release_year, release_date,
               plot_summary, detailed_plot, tagline, runtime_min,
               imdb_rating, tmdb_rating, vote_count, popularity,
               language, poster_path
        FROM movies
        WHERE title IS NOT NULL AND title != ''
        ORDER BY COALESCE(vote_count, 0) DESC
    """)
    movies = cursor.fetchall()
    movie_title_count = 0

    for movie in movies:
        try:
            movie_chunks = build_movie_chunks(cursor, movie)
            for chunk in movie_chunks:
                if len(chunk["text"]) > 30:
                    chunks.append(chunk)
                    chunk_type_counts[chunk["chunk_type"]] = chunk_type_counts.get(chunk["chunk_type"], 0) + 1
            movie_title_count += 1
        except Exception as e:
            print(f"   ⚠️ Error processing movie {movie[3]}: {e}")

    print(f"   ✅ {movie_title_count} movies → {sum(1 for c in chunks if c['source_type']=='movie')} chunks")

    # ── TV Shows ───────────────────────────────────────
    print("   📺 Building TV show chunks (semantic V2)...")
    cursor.execute("""
        SELECT show_id, tmdb_id, imdb_id, title, start_year, end_year,
               first_air_date, plot_summary, detailed_plot, tagline,
               total_seasons, total_episodes, episode_runtime,
               imdb_rating, tmdb_rating, vote_count, popularity,
               language, poster_path, status, network
        FROM tv_shows
        WHERE title IS NOT NULL AND title != ''
        ORDER BY COALESCE(vote_count, 0) DESC
    """)
    shows = cursor.fetchall()
    show_title_count = 0

    for show in shows:
        try:
            show_chunks = build_show_chunks(cursor, show)
            for chunk in show_chunks:
                if len(chunk["text"]) > 30:
                    chunks.append(chunk)
                    chunk_type_counts[chunk["chunk_type"]] = chunk_type_counts.get(chunk["chunk_type"], 0) + 1
            show_title_count += 1
        except Exception as e:
            print(f"   ⚠️ Error processing show {show[3]}: {e}")

    print(f"   ✅ {show_title_count} TV shows → {sum(1 for c in chunks if c['source_type']=='tv_show')} chunks")
    
    # Print chunk type breakdown
    print(f"\n   📊 Chunk type breakdown:")
    for ctype, count in sorted(chunk_type_counts.items()):
        print(f"      {ctype}: {count:,}")

    conn.close()
    return chunks


def main():
    create_tables()

    print("=" * 60)
    print("🚀 SciFi-Bot — Building Semantic Chunks (V2)")
    print("=" * 60)

    chunks = build_all_chunks()

    if not chunks:
        print("\n   ❌ No chunks created. Have you run the data ingestion scripts first?")
        print("      1. python data/ingest_tmdb.py")
        print("      2. python data/ingest_imdb.py")
        print("      3. python data/ingest_wikipedia.py  (optional)")
        return

    # Save chunks to JSON
    chunks_json_path = DATA_DIR / "chunks.json"
    with open(chunks_json_path, "w", encoding="utf-8") as f:
        json.dump(chunks, f, indent=2, ensure_ascii=False)

    # Stats
    total_chars = sum(len(c["text"]) for c in chunks)
    avg_chars = total_chars // len(chunks) if chunks else 0

    print(f"\n📊 Chunk Statistics:")
    print(f"   Total chunks:       {len(chunks):,}")
    print(f"   Total characters:   {total_chars:,}")
    print(f"   Average chunk size: {avg_chars} chars")
    print(f"   Saved to: {chunks_json_path}")
    
    # Unique titles
    unique_titles = len(set(c["title"] for c in chunks))
    print(f"   Unique titles:      {unique_titles:,}")


if __name__ == "__main__":
    main()
