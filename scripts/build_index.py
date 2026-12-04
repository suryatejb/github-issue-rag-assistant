from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.retrieval.dense import DenseIndex, HashingEmbeddingBackend, SentenceTransformerEmbeddingBackend
from app.search import _latest_snapshot, _load_passages_from_snapshot


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build semantic embeddings for the latest issue snapshot")
    parser.add_argument("--snapshot-root", type=Path, default=Path("data/snapshots"), help="snapshot root directory")
    parser.add_argument("--backend", choices=["sentence-transformers", "hashing"], default="sentence-transformers")
    parser.add_argument(
        "--model",
        default="sentence-transformers/all-MiniLM-L6-v2",
        help="sentence-transformers model name used when --backend sentence-transformers",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    snapshot_dir = _latest_snapshot(args.snapshot_root)
    if snapshot_dir is None:
        raise SystemExit(f"No snapshot directories found under {args.snapshot_root}")

    passages, _ = _load_passages_from_snapshot(snapshot_dir)
    revision = None
    manifest_path = snapshot_dir / "snapshot_manifest.json"
    if args.backend == "sentence-transformers" and manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if "embedding_model" in manifest:
            if args.model != manifest["embedding_model"]:
                raise SystemExit("The embedding model must match the model used to chunk the snapshot.")
            revision = manifest.get("model_revision")
            if not revision:
                raise SystemExit("The chunked snapshot does not record an embedding model revision.")
    backend = _build_backend(args.backend, args.model, revision=revision)
    index = DenseIndex.build(passages, backend=backend)
    path = index.save(snapshot_dir)

    print(f"Built semantic index with {len(passages)} passages")
    print(f"Saved semantic index to {path}")


def _build_backend(backend_name: str, model_name: str, *, revision: str | None = None):
    if backend_name == "hashing":
        return HashingEmbeddingBackend()
    return SentenceTransformerEmbeddingBackend(model_name=model_name, revision=revision)


if __name__ == "__main__":
    main()
