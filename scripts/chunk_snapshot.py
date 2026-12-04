from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from app.chunking import create_chunked_snapshot


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a separate token-bounded snapshot")
    parser.add_argument("--snapshot", type=Path, required=True, help="frozen source snapshot directory")
    parser.add_argument("--output", type=Path, required=True, help="new derived snapshot directory")
    parser.add_argument("--model", default="sentence-transformers/all-MiniLM-L6-v2", help="embedding model")
    parser.add_argument("--revision", help="40-character model commit hash; defaults to the current Hugging Face revision")
    args = parser.parse_args()

    try:
        import sentence_transformers
        import tokenizers
        import transformers
        from huggingface_hub import model_info
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:
        parser.error(f"Install the semantic extra before chunking: {exc}")

    revision = args.revision or model_info(args.model).sha
    if not revision or not re.fullmatch(r"[0-9a-f]{40}", revision):
        parser.error("A 40-character model commit hash is required for reproducibility.")
    model = SentenceTransformer(args.model, revision=revision)
    if model.max_seq_length is None:
        parser.error("The embedding model does not declare a maximum sequence length.")
    max_tokens = min(255, model.max_seq_length)
    manifest = create_chunked_snapshot(
        args.snapshot,
        args.output,
        model.tokenizer,
        model_name=args.model,
        model_revision=revision,
        max_tokens=max_tokens,
        library_versions={
            "python": sys.version.split()[0],
            "sentence_transformers": sentence_transformers.__version__,
            "transformers": transformers.__version__,
            "tokenizers": tokenizers.__version__,
        },
    )
    print(
        f"Split {manifest['split_passage_count']} of {manifest['source_passage_count']} passages "
        f"into a total of {manifest['passage_count']} passages."
    )
    print(f"Maximum token count including special tokens: {max_tokens}")
    print(f"Derived snapshot written to {args.output}")


if __name__ == "__main__":
    main()
