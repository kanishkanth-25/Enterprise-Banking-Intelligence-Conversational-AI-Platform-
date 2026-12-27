import subprocess
import sys

from app.config import INDEX_DIR


if not (INDEX_DIR / "index.faiss").exists():
    print("Vector index is missing. Building it from /app/data...", flush=True)
    try:
        subprocess.run(
            [sys.executable, "-m", "app.rag.indexer"],
            check=True,
        )
    except subprocess.CalledProcessError:
        print(
            "Index build failed. Start FastAPI without retrieval if you want to upload documents later.",
            flush=True,
        )

subprocess.run(
    [
        sys.executable,
        "-m",
        "uvicorn",
        "app.main:app",
        "--host",
        "0.0.0.0",
        "--port",
        "8000",
    ],
    check=True,
)
