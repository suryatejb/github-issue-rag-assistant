from __future__ import annotations

import hashlib
import json
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from app.models import Passage


class OffsetTokenizer(Protocol):
    is_fast: bool

    def encode(self, text: str, **kwargs: Any) -> list[int]: ...

    def __call__(self, text: str, **kwargs: Any) -> Any: ...

    def num_special_tokens_to_add(self, pair: bool = False) -> int: ...


def _token_count(tokenizer: OffsetTokenizer, text: str) -> int:
    return len(tokenizer.encode(text, add_special_tokens=True, truncation=False, verbose=False))


def chunk_passages(
    passages: list[Passage], tokenizer: OffsetTokenizer, *, max_tokens: int = 255
) -> list[Passage]:
    if not tokenizer.is_fast:
        raise ValueError("A fast tokenizer with character offsets is required.")
    content_limit = max_tokens - tokenizer.num_special_tokens_to_add(pair=False)
    if max_tokens >= 256 or content_limit < 1:
        raise ValueError("The token limit must be below 256 and leave room for content and special tokens.")

    result: list[Passage] = []
    for passage in passages:
        if _token_count(tokenizer, passage.text) <= max_tokens:
            result.append(passage)
            continue

        remaining = passage.text
        texts: list[str] = []
        while _token_count(tokenizer, remaining) > max_tokens:
            offsets = tokenizer(
                remaining,
                add_special_tokens=False,
                return_offsets_mapping=True,
                truncation=False,
                verbose=False,
            )["offset_mapping"]
            boundary = min(content_limit, len(offsets) - 1)
            while boundary > 0:
                end = offsets[boundary][0]
                if end > 0 and offsets[boundary - 1][1] <= end:
                    candidate = remaining[:end]
                    if _token_count(tokenizer, candidate) <= max_tokens:
                        break
                boundary -= 1
            if boundary <= 0:
                raise ValueError(f"Cannot split passage {passage.passage_id} at a safe token boundary.")
            texts.append(remaining[:end])
            remaining = remaining[end:]
        texts.append(remaining)

        if "".join(texts) != passage.text:
            raise ValueError(f"Chunking lost text from passage {passage.passage_id}.")
        for index, text in enumerate(texts, start=1):
            if _token_count(tokenizer, text) > max_tokens:
                raise ValueError(f"Chunk {index} of passage {passage.passage_id} exceeds the token limit.")
            result.append(passage.model_copy(update={"passage_id": f"{passage.passage_id}#c{index}", "text": text}))

    ids = [passage.passage_id for passage in result]
    if len(ids) != len(set(ids)):
        raise ValueError("The resulting passage IDs are not unique.")
    return result


def create_chunked_snapshot(
    source_dir: Path,
    output_dir: Path,
    tokenizer: OffsetTokenizer,
    *,
    model_name: str,
    model_revision: str,
    max_tokens: int = 255,
    library_versions: dict[str, str] | None = None,
) -> dict[str, Any]:
    source_dir = source_dir.resolve(strict=True)
    output_dir = output_dir.resolve()
    if source_dir == output_dir or source_dir in output_dir.parents or output_dir in source_dir.parents:
        raise ValueError("The derived snapshot must be separate from the source snapshot.")
    if output_dir.exists():
        raise FileExistsError(f"Derived snapshot already exists: {output_dir}")
    if not model_name or not model_revision:
        raise ValueError("The embedding model name and revision are required.")

    manifest_path = source_dir / "snapshot_manifest.json"
    source_manifest_bytes = manifest_path.read_bytes()
    source_manifest = json.loads(source_manifest_bytes)
    source_files: dict[str, bytes] = {}
    source_hashes: dict[str, str] = {}
    for name in ("issues.json", "comments.json", "passages.json"):
        content = (source_dir / name).read_bytes()
        digest = hashlib.sha256(content).hexdigest()
        if digest != source_manifest["sha256"][name]:
            raise ValueError(f"Source snapshot hash mismatch: {name}")
        source_files[name] = content
        source_hashes[name] = digest

    issues = json.loads(source_files["issues.json"])
    comments = json.loads(source_files["comments.json"])
    passages = [Passage.model_validate(item) for item in json.loads(source_files["passages.json"])]
    for key, items in (("issue_count", issues), ("comment_count", comments), ("passage_count", passages)):
        if source_manifest[key] != len(items):
            raise ValueError(f"Source snapshot {key} does not match the data.")
    chunks = chunk_passages(passages, tokenizer, max_tokens=max_tokens)
    chunk_ids = {chunk.passage_id for chunk in chunks}
    split_count = sum(passage.passage_id not in chunk_ids for passage in passages)

    output_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".chunking-", dir=output_dir.parent) as temp_dir:
        staging = Path(temp_dir) / "snapshot"
        staging.mkdir()
        for name in ("issues.json", "comments.json"):
            (staging / name).write_bytes(source_files[name])
        (staging / "passages.json").write_text(
            json.dumps([passage.model_dump(mode="json") for passage in chunks], indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        manifest = {
            "repository": source_manifest["repository"],
            "collected_at_utc": source_manifest["collected_at_utc"],
            "derived_at_utc": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "issue_count": len(issues),
            "comment_count": len(comments),
            "source_passage_count": len(passages),
            "split_passage_count": split_count,
            "passage_count": len(chunks),
            "embedding_model": model_name,
            "model_revision": model_revision,
            "max_tokens": max_tokens,
            "special_tokens_included": True,
            "library_versions": library_versions or {},
            "source_manifest_sha256": hashlib.sha256(source_manifest_bytes).hexdigest(),
            "source_sha256": source_hashes,
            "sha256": {
                name: hashlib.sha256((staging / name).read_bytes()).hexdigest()
                for name in ("issues.json", "comments.json", "passages.json")
            },
        }
        (staging / "snapshot_manifest.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        staging.rename(output_dir)
    return manifest
