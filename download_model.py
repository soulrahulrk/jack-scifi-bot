"""
Download the Phi-3.5-mini GGUF model from Hugging Face.

Usage:
    python download_model.py
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import MODELS_DIR, MODEL_FILENAME, MODEL_HF_REPO, MODEL_PATH


def main():
    MODELS_DIR.mkdir(parents=True, exist_ok=True)

    if MODEL_PATH.exists():
        size_gb = MODEL_PATH.stat().st_size / (1024**3)
        print(f"✅ Model already exists: {MODEL_PATH} ({size_gb:.2f} GB)")
        return

    print("=" * 60)
    print("🚀 SciFi-Bot — Model Download")
    print("=" * 60)
    print(f"   Repository: {MODEL_HF_REPO}")
    print(f"   File:       {MODEL_FILENAME}")
    print(f"   Dest:       {MODEL_PATH}")
    print(f"   Size:       ~2.4 GB")
    print()

    try:
        from huggingface_hub import hf_hub_download

        print("⬇️ Downloading model (this may take 5-15 minutes)...")
        path = hf_hub_download(
            repo_id=MODEL_HF_REPO,
            filename=MODEL_FILENAME,
            local_dir=str(MODELS_DIR),
            local_dir_use_symlinks=False,
        )
        print(f"\n✅ Model downloaded to: {path}")

    except ImportError:
        print("❌ huggingface-hub not installed. Install with:")
        print("   pip install huggingface-hub")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Download failed: {e}")
        print("\nAlternative: Download manually from:")
        print(f"   https://huggingface.co/{MODEL_HF_REPO}")
        print(f"   and place '{MODEL_FILENAME}' in the 'models/' folder.")
        sys.exit(1)


if __name__ == "__main__":
    main()
