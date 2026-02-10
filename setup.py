"""
SciFi-Bot — Complete Setup Script
Runs all data pipeline steps in order.

Usage:
    python setup.py              # Run full pipeline
    python setup.py --step 1     # Run specific step only
"""
import argparse
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def step1_setup_db():
    """Step 1: Create database schema."""
    print("\n" + "=" * 60)
    print("📋 STEP 1: Setting up database")
    print("=" * 60)
    from data.setup_db import create_tables
    create_tables()


def step2_download_model():
    """Step 2: Download the LLM model."""
    print("\n" + "=" * 60)
    print("📋 STEP 2: Downloading LLM model")
    print("=" * 60)
    from download_model import main as download_main
    download_main()


def step3_ingest_tmdb():
    """Step 3: Ingest data from TMDB API."""
    print("\n" + "=" * 60)
    print("📋 STEP 3: Ingesting TMDB data")
    print("=" * 60)
    from config import TMDB_API_KEY
    if not TMDB_API_KEY or TMDB_API_KEY == "your_tmdb_api_key_here":
        print("⚠️  TMDB API key not set!")
        print("   1. Go to https://www.themoviedb.org/settings/api")
        print("   2. Create a free account and get an API key")
        print("   3. Set TMDB_API_KEY=your_key in the .env file")
        print("   Skipping TMDB ingestion...")
        return
    from data.ingest_tmdb import main as tmdb_main
    sys.argv = [sys.argv[0], "--resume"]  # use resume mode
    tmdb_main()


def step4_ingest_imdb():
    """Step 4: Ingest data from IMDB datasets."""
    print("\n" + "=" * 60)
    print("📋 STEP 4: Ingesting IMDB data")
    print("=" * 60)
    print("   ⚠️ This downloads ~700MB of IMDB data files.")
    print("   You can skip this step if you only want TMDB data.")
    from data.ingest_imdb import main as imdb_main
    sys.argv = [sys.argv[0]]
    imdb_main()


def step5_ingest_wikipedia():
    """Step 5: Fetch Wikipedia plot summaries."""
    print("\n" + "=" * 60)
    print("📋 STEP 5: Fetching Wikipedia plots")
    print("=" * 60)
    from data.ingest_wikipedia import main as wiki_main
    sys.argv = [sys.argv[0], "--limit", "200"]  # start with top 200
    wiki_main()


def step6_build_chunks():
    """Step 6: Build text chunks from database."""
    print("\n" + "=" * 60)
    print("📋 STEP 6: Building text chunks")
    print("=" * 60)
    from data.build_chunks import main as chunks_main
    chunks_main()


def step7_build_index():
    """Step 7: Build FAISS vector index."""
    print("\n" + "=" * 60)
    print("📋 STEP 7: Building FAISS vector index")
    print("=" * 60)
    from data.build_index import main as index_main
    index_main()


ALL_STEPS = {
    1: ("Setup Database", step1_setup_db),
    2: ("Download LLM Model", step2_download_model),
    3: ("Ingest TMDB Data", step3_ingest_tmdb),
    4: ("Ingest IMDB Data", step4_ingest_imdb),
    5: ("Fetch Wikipedia Plots", step5_ingest_wikipedia),
    6: ("Build Text Chunks", step6_build_chunks),
    7: ("Build FAISS Index", step7_build_index),
}


def main():
    parser = argparse.ArgumentParser(description="SciFi-Bot Setup Pipeline")
    parser.add_argument("--step", type=int, choices=range(1, 8),
                        help="Run a specific step (1-7)")
    parser.add_argument("--skip-imdb", action="store_true",
                        help="Skip IMDB download (saves ~700MB)")
    parser.add_argument("--skip-wiki", action="store_true",
                        help="Skip Wikipedia plot fetching")
    args = parser.parse_args()

    print("🚀" * 30)
    print("   SciFi-Bot — Complete Setup Pipeline")
    print("🚀" * 30)

    if args.step:
        step_name, step_func = ALL_STEPS[args.step]
        print(f"\nRunning step {args.step}: {step_name}")
        step_func()
    else:
        print("\nRunning all steps...\n")
        print("Steps:")
        for num, (name, _) in ALL_STEPS.items():
            skip = ""
            if num == 4 and args.skip_imdb:
                skip = " [SKIP]"
            if num == 5 and args.skip_wiki:
                skip = " [SKIP]"
            print(f"  {num}. {name}{skip}")

        step1_setup_db()
        step2_download_model()
        step3_ingest_tmdb()

        if not args.skip_imdb:
            step4_ingest_imdb()
        else:
            print("\n⏭️ Skipping IMDB ingestion (--skip-imdb)")

        if not args.skip_wiki:
            step5_ingest_wikipedia()
        else:
            print("\n⏭️ Skipping Wikipedia plots (--skip-wiki)")

        step6_build_chunks()
        step7_build_index()

    print("\n" + "=" * 60)
    print("🎉 Setup complete! Start the chatbot with:")
    print("   streamlit run app.py")
    print("=" * 60)


if __name__ == "__main__":
    main()
