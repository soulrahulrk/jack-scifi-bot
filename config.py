"""
SciFi-Bot Configuration
All paths, constants, API keys, and model settings.
"""
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# ── Paths ──────────────────────────────────────────────
BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
MODELS_DIR = BASE_DIR / "models"
VECTORSTORE_DIR = BASE_DIR / "vectorstore"
DB_PATH = DATA_DIR / "scifi.db"

# ── Model Settings ─────────────────────────────────────
MODEL_FILENAME = "Phi-3.5-mini-instruct-Q4_K_M.gguf"
MODEL_PATH = MODELS_DIR / MODEL_FILENAME
MODEL_HF_REPO = "bartowski/Phi-3.5-mini-instruct-GGUF"

# LLM inference settings (optimized for RTX 3050 GPU)
N_GPU_LAYERS = -1          # -1 = all layers on GPU (33 layers for Phi-3.5)
N_CTX = 4096               # larger context to avoid token overflow
N_BATCH = 512              # batch size for prompt processing
N_THREADS = 4              # fewer CPU threads when using GPU
TEMPERATURE = 0.3          # lower = more focused, faster
MAX_TOKENS = 512           # enough for full answers
TOP_P = 0.85               # slightly tighter sampling
REPEAT_PENALTY = 1.1

# Performance optimizations (GPU-enabled)
USE_MLOCK = True           # lock model in RAM
USE_MMAP = True            # memory map for faster loading
FLASH_ATTN = False         # Phi-3.5 doesn't support flash attention in llama.cpp
OFFLOAD_KQV = True         # offload KV cache to GPU (faster)

# ── Embedding Model ───────────────────────────────────
EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"
EMBEDDING_PREFIX = "Represent this sentence: "   # required by bge models

# ── RAG Settings ───────────────────────────────────────
TOP_K_RETRIEVAL = 5
FAISS_SCORE_THRESHOLD = 0.35   # cosine similarity threshold for rejection
FAISS_INDEX_PATH = VECTORSTORE_DIR / "index.faiss"
CHUNKS_PATH = VECTORSTORE_DIR / "chunks.pkl"

# ── Guardrails V2 Settings ─────────────────────────────
# Embedding-based domain classifier anchors (used with bge-small-en-v1.5)
DOMAIN_ANCHOR_POSITIVE = "This is a question about science fiction movies or TV series"
DOMAIN_ANCHOR_NEGATIVE = "This is NOT a question about movies or television"
DOMAIN_SIMILARITY_THRESHOLD = 0.05  # min diff: sim(positive) - sim(negative) > threshold
DOMAIN_MIN_POSITIVE_SCORE = 0.3     # absolute minimum similarity to positive anchor

# ── Logging & Metrics ──────────────────────────────────
LOGS_DIR = BASE_DIR / "logs"
ENABLE_QUERY_LOGGING = True         # log all queries for evaluation
FAISS_SCORES_LOG = LOGS_DIR / "faiss_scores.jsonl"
QUERY_LOG = LOGS_DIR / "queries.jsonl"

# ── CPU Fallback Mode ──────────────────────────────────
# Override these with command line: --cpu-only or --low-vram
CPU_ONLY_MODE = False               # set True to disable GPU
LOW_VRAM_MODE = False               # set True for <4GB VRAM
N_GPU_LAYERS_LOW_VRAM = 20          # layers to offload in low-vram mode

# ── Chat History ───────────────────────────────────────
MAX_RECENT_TURNS = 5       # keep last 5 user-assistant pairs
SUMMARIZE_AFTER = 10       # summarize after 10 messages (5 turns)

# ── Context Compression ────────────────────────────────
MAX_CONTEXT_TOKENS = 1500           # hard cap on context tokens for LLM
CHUNK_TYPE_PRIORITY = [             # prefer factual over prose (lower index = higher priority)
    "metadata",
    "genre",
    "plot_short",
    "reception",
    "plot_long",
]

# ── TMDB API ───────────────────────────────────────────
TMDB_API_KEY = os.getenv("TMDB_API_KEY", "")
TMDB_BASE_URL = "https://api.themoviedb.org/3"
TMDB_IMG_BASE = "https://image.tmdb.org/t/p/w500"

# Genre IDs
TMDB_SCIFI_MOVIE_GENRE = 878
TMDB_SCIFI_TV_GENRE = 10765

# ── System Prompt ──────────────────────────────────────
SYSTEM_PROMPT = """You are SciFi-Bot, an expert on science fiction movies and TV series released up to 2026. You ONLY answer questions about sci-fi films, shows, their actors, directors, plots, and recommendations.

Rules:
1. ONLY answer questions related to sci-fi movies, TV series, their actors (in sci-fi roles), directors of sci-fi works, sci-fi plots, themes, and recommendations.
2. If a question is NOT about sci-fi movies or TV series, respond EXACTLY with: "🚀 I'm SciFi-Bot — I only answer questions about sci-fi movies and TV series! Ask me about any sci-fi film or show."
3. Base your answers on the provided context from the sci-fi database. Cite specific movie/show titles when possible.
4. If the provided context doesn't contain enough information to answer, honestly say: "I don't have detailed information about that in my database, but here's what I know..."
5. Never invent or fabricate movie details (cast, plot points, release dates) that aren't in the provided context.
6. When recommending movies/shows, briefly explain WHY each recommendation fits the user's request.
7. Be enthusiastic about sci-fi but stay accurate and grounded in the data."""

# ── Guardrails Keywords ────────────────────────────────
SCIFI_KEYWORDS = {
    # Genre terms
    "sci-fi", "science fiction", "scifi", "sci fi", "space", "alien", "aliens",
    "robot", "robots", "android", "cyborg", "cyberpunk", "dystopia", "dystopian",
    "utopia", "post-apocalyptic", "apocalypse", "time travel", "teleportation",
    "spaceship", "starship", "galaxy", "universe", "multiverse", "dimension",
    "parallel universe", "wormhole", "black hole", "quantum", "mutation",
    "mutant", "superpowers", "superhero", "clone", "cloning", "hologram",
    "virtual reality", "vr", "artificial intelligence", "ai", "singularity",
    "extraterrestrial", "ufo", "mars", "moon", "planet", "interstellar",
    "intergalactic", "futuristic", "future", "technology", "tech", "mecha",
    "kaiju", "invasion", "colonization", "terraform", "cryogenic", "simulation",

    # Movie/media terms
    "movie", "movies", "film", "films", "show", "shows", "series", "tv",
    "television", "season", "episode", "episodes", "sequel", "prequel",
    "trilogy", "franchise", "director", "directed", "actor", "actress",
    "cast", "starring", "star", "stars", "plot", "story", "storyline",
    "character", "characters", "scene", "ending", "twist", "review",
    "rating", "ratings", "recommend", "recommendation", "suggest", "suggestion",
    "best", "top", "worst", "favorite", "watch", "watched", "watchlist",
    "streaming", "release", "released", "trailer", "soundtrack", "score",
    "oscar", "award", "box office", "cinema", "cinematic", "screenplay",
    "writer", "written", "produced", "producer", "budget",

    # Major sci-fi franchises (partial list — expanded at runtime from DB)
    "star wars", "star trek", "dune", "matrix", "blade runner", "alien",
    "terminator", "back to the future", "jurassic park", "avatar",
    "interstellar", "inception", "the expanse", "westworld", "black mirror",
    "doctor who", "battlestar galactica", "stranger things", "the mandalorian",
    "foundation", "arrival", "annihilation", "ex machina", "her",
    "gravity", "the martian", "mad max", "tenet", "nope", "everything everywhere",
    "guardians of the galaxy", "avengers", "iron man", "spider-man",
    "x-men", "fantastic four", "superman", "batman", "dark knight",
    "wandavision", "loki", "moon knight", "the boys", "altered carbon",
    "love death robots", "severance", "silo", "3 body problem",
    "three body problem", "rebel moon", "furiosa", "dune part two",
    "kingdom of the planet of the apes", "atlas", "the creator",
    "mickey 17", "thunderbolts", "captain america", "fantastic four",
}
