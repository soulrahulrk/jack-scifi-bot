# Jack 🤖 — Sci-Fi Expert

A **domain-restricted AI chatbot** named **Jack** that answers questions exclusively about sci-fi movies and TV series (up to 2026). Uses RAG (Retrieval-Augmented Generation) with a local LLM for accurate, grounded responses.

## What's New in v2

| Feature | v1 | v2 |
|---------|----|----|  
| Guardrails | Keyword-only | **Embedding-based domain classifier** |
| Chunking | Single text blob | **5 semantic chunk types** per title |
| Memory | Basic sliding window | **Entity-aware** conversation tracking |
| Context | Raw chunks | **Compressed & deduplicated** |
| Logging | None | **Full query + FAISS score logging** |
| GPU modes | Full GPU only | **CPU-only & low-VRAM options** |
| Versioning | None | **data_version.json** tracking |

**Key Features:**
- 🎬 ~3,600 unique sci-fi titles (movies & TV) from TMDB, indexed as 18,000+ semantic chunks
- 🧠 Local LLM (Phi-3.5-mini) — no API costs, runs offline
- 🔒 Multi-layer guardrails to stay on-topic (keywords → embedding similarity → FAISS score → system prompt)
- ⚡ GPU-accelerated inference (~25-35 tok/s on RTX 3050)
- 💬 Entity-aware conversational memory with sliding window + summarization
- 📊 Query logging and evaluation tools for FAISS score calibration

## Data Coverage & Limitations

**What the bot knows:**
- Titles, release dates, genres, and vote counts from TMDB
- Plot summaries (mostly short overviews, some longer Wikipedia summaries)
- Synthetically generated reception summaries based on vote data

**What the bot does NOT know:**
- Detailed cast/crew filmographies
- Specific scene descriptions or dialogue
- Behind-the-scenes trivia not in TMDB overviews
- Titles not tagged as "Science Fiction" on TMDB

**Honest numbers:**
| Metric | Value | Notes |
|--------|-------|-------|
| Unique titles | ~3,600 | Movies + TV series combined |
| Searchable chunks | ~18,000 | 5 chunk types per title |
| Wikipedia plots | ~500 | Extended summaries for popular titles |
| Data cutoff | 2026 | Latest titles may have partial info |

## Requirements

- **Python 3.12** (cu124 wheels require 3.8–3.12)
- **NVIDIA GPU** with 6GB+ VRAM (RTX 3050 or better) — or use `--cpu-only` mode
- **CUDA Toolkit 12.4** (for GPU mode)
- **~5GB disk space** (model 2.2GB + data 2.5GB)

## Quick Start

```powershell
# 1. Create Python 3.12 virtual environment
python -m venv venv
.\venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt
pip install llama-cpp-python --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cu124

# 3. Set TMDB API key in .env
echo "TMDB_API_KEY=your_key_here" > .env

# 4. Run data pipeline (downloads model, fetches data, builds index)
python setup.py

# 5. Launch chatbot
$env:PATH = "C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.4\bin;$env:PATH"
streamlit run app.py

# Alternative: CPU-only mode (slower, no GPU required)
streamlit run app.py -- --cpu-only

# Alternative: Low-VRAM mode (for 4GB GPUs)
streamlit run app.py -- --low-vram
```

## How It Works

```
User: "What are some movies like Interstellar?"
                    │
    ┌───────────────┴───────────────┐
    │  Layer 1: Keyword Check       │  ✓ Contains "movies", "like"
    └───────────────┬───────────────┘
                    │
    ┌───────────────┴───────────────┐
    │  Embed Query (bge-small)      │  → 384-dim vector
    └───────────────┬───────────────┘
                    │
    ┌───────────────┴───────────────┐
    │  FAISS Search (top-5 chunks)  │  → Interstellar, Gravity, Arrival...
    └───────────────┬───────────────┘
                    │
    ┌───────────────┴───────────────┐
    │  Layer 2: Score Check (>0.35) │  ✓ Score 0.72
    └───────────────┬───────────────┘
                    │
    ┌───────────────┴───────────────┐
    │  Build Prompt + Chat History  │  Context + last 5 turns
    └───────────────┬───────────────┘
                    │
    ┌───────────────┴───────────────┐
    │  LLM Generation (Phi-3.5-mini)│  Layer 3: System prompt guardrail
    └───────────────┬───────────────┘
                    │
                    ▼
    "Based on Interstellar's themes of space exploration and time dilation,
     I recommend: Gravity (2013), Arrival (2016), The Martian (2015)..."
```

## Data Sources

| Source | Content | Unique Titles |
|--------|---------|---------------|
| TMDB API | Movies, TV shows, ratings, overviews | ~3,600 |
| Wikipedia | Extended plot summaries | ~500 |

**Note:** The "18,000+ chunks" refers to semantic search segments, not unique titles. Each title generates ~5 chunks (metadata, genre, plot_short, plot_long, reception) for better retrieval.

All data is indexed with FAISS for semantic search using bge-small-en-v1.5 embeddings.

## Project Structure

```
scifi-llm/
├── app.py              # Streamlit chat interface
├── rag.py              # RAG pipeline (retrieve + compress + generate)
├── config.py           # All settings (model, paths, thresholds)
├── guardrails.py       # Multi-layer domain restriction (V2: embedding-based)
├── chat_history.py     # Entity-aware conversation memory
├── metrics.py          # Query logging and latency tracking
├── evaluate.py         # FAISS score analysis and calibration
├── setup.py            # Data pipeline orchestrator
├── data_version.json   # Dataset versioning info
├── data/
│   ├── ingest_tmdb.py      # TMDB API fetcher
│   ├── ingest_imdb.py      # IMDB dataset parser
│   ├── ingest_wikipedia.py # Wikipedia plot fetcher
│   ├── build_chunks.py     # Semantic chunking (5 types per title)
│   ├── build_index.py      # FAISS index builder
│   └── scifi.db            # SQLite database
├── models/
│   └── Phi-3.5-mini-instruct-Q4_K_M.gguf (2.2GB)
├── vectorstore/
│   ├── index.faiss (27MB)
│   └── chunks.pkl (15MB)
└── logs/
    ├── queries.jsonl       # Query history for analysis
    └── faiss_scores.jsonl  # FAISS scores for calibration
```

## Tech Stack

| Component | Technology | Purpose |
|-----------|------------|---------|
| LLM | Phi-3.5-mini (Q4_K_M, 3.8B params) | Text generation |
| Inference | llama-cpp-python + CUDA | GPU acceleration |
| Embeddings | bge-small-en-v1.5 (33M params) | Semantic search |
| Vector DB | FAISS | Fast similarity search |
| Database | SQLite | Structured movie data |
| Frontend | Streamlit | Chat interface |

## Configuration

Key settings in `config.py`:

```python
N_GPU_LAYERS = -1      # All layers on GPU
N_CTX = 4096           # Context window
MAX_TOKENS = 512       # Max response length
TOP_K_RETRIEVAL = 5    # Retrieved chunks per query
FAISS_SCORE_THRESHOLD = 0.35  # Minimum relevance score
```

## Guardrails

The chatbot uses 4 layers to stay on-topic:

1. **Keyword Gate (Layer 1a)** — Quick reject for queries without sci-fi/movie terms
2. **Embedding Similarity (Layer 1b)** — Compares query embedding to sci-fi vs general anchors
3. **FAISS Score (Layer 2)** — Rejects queries with similarity < 0.35 to any indexed content
4. **System Prompt (Layer 3)** — LLM instructed to decline off-topic questions

**What the bot refuses:**
- General knowledge questions ("What's the capital of France?")
- Non-sci-fi movie/TV questions ("Best romantic comedies?")
- Coding help, recipes, advice, etc.
- Questions about people not in the context of sci-fi roles

Example rejection:
```
User: "How do I cook pasta?"
Jack: "🤖 Hey! I'm Jack, your sci-fi expert. I can only help with sci-fi movies and TV shows!"
```

## Evaluation & Calibration

Run the evaluation script to analyze FAISS scores and tune thresholds:

```bash
python evaluate.py
```

This generates reports on:
- FAISS score distributions (what scores indicate relevance?)
- Rejection rates by layer (are guardrails too strict/lenient?)
- Query latency breakdown (where are the bottlenecks?)

## Interactive browser demo

[Open Jack · Sci-fi finder](https://portfoliork-gamma.vercel.app/demos/jack-rag-assistant.html)

Explore 18 curated sci-fi films. Search by title or theme, inspect shared tags, follow similar titles and keep a session watchlist. The demo uses local text and tag matching. The full Python assistant uses a separate movie index and language model.

Open [the standalone HTML file](browser-demo/index.html) locally to try it offline. It runs entirely in the browser without a server, account or API key.

### Retrieval checks

Run `python -m unittest test_context` with NumPy and python-dotenv. These offline tests exercise context construction without loading model weights. Passage score comes first, then type priority. The title and year distinguish remakes when year is present. The text budget uses four characters per configured token. This is an estimate and excludes prompt framing. See [Haystack document joining](https://github.com/deepset-ai/haystack/blob/604d2963c/haystack/components/joiners/document_joiner.py) for a design reference.
