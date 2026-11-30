from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from app.chunking import chunk_passages, create_chunked_snapshot
from app.models import Passage


class CharacterTokenizer:
    is_fast = True

    def num_special_tokens_to_add(self, pair: bool = False) -> int:
        return 2

    def encode(self, text: str, **kwargs) -> list[int]:
        tokens = [ord(character) for character in text]
        return [101, *tokens, 102] if kwargs.get("add_special_tokens", True) else tokens

    def __call__(self, text: str, **kwargs):
        return {"offset_mapping": [(index, index + 1) for index in range(len(text))]}


def _passage(passage_id: str, text: str) -> Passage:
    return Passage(
        passage_id=passage_id,
        issue_number=1,
        kind="issue_body",
        source_url="https://example.com/issues/1",
        text=text,
        position=0,
    )


def test_chunking_preserves_short_ids_and_all_long_text() -> None:
    tokenizer = CharacterTokenizer()
    short = _passage("issue-1-body", "s" * 253)
    original_text = " \n" + ("Text\t🌱\n" * 120) + " trailing  "
    long = _passage("issue-2-body", original_text)

    chunks = chunk_passages([short, long], tokenizer, max_tokens=255)

    assert chunks[0] == short
    split = chunks[1:]
    assert len(split) > 2
    assert [chunk.passage_id for chunk in split] == [
        f"issue-2-body#c{index}" for index in range(1, len(split) + 1)
    ]
    assert "".join(chunk.text for chunk in split) == original_text
    assert all(len(tokenizer.encode(chunk.text)) < 256 for chunk in chunks)
    assert all(chunk.source_url == long.source_url for chunk in split)


def test_chunking_splits_at_strict_256_token_boundary() -> None:
    tokenizer = CharacterTokenizer()
    chunks = chunk_passages([_passage("issue-1-body", "x" * 254)], tokenizer, max_tokens=255)
    assert len(chunks) == 2
    assert "".join(chunk.text for chunk in chunks) == "x" * 254
    assert all(len(tokenizer.encode(chunk.text)) < 256 for chunk in chunks)


def test_chunking_with_real_fast_tokenizer_preserves_original_characters() -> None:
    tokenizers = pytest.importorskip("tokenizers")
    transformers = pytest.importorskip("transformers")
    vocabulary = {"[UNK]": 0, "[CLS]": 1, "[SEP]": 2, "hello": 3, "world": 4, "!": 5}
    inner = tokenizers.Tokenizer(tokenizers.models.WordPiece(vocabulary, unk_token="[UNK]"))
    inner.pre_tokenizer = tokenizers.pre_tokenizers.Whitespace()
    inner.post_processor = tokenizers.processors.TemplateProcessing(
        single="[CLS] $A [SEP]", special_tokens=[("[CLS]", 1), ("[SEP]", 2)]
    )
    tokenizer = transformers.PreTrainedTokenizerFast(
        tokenizer_object=inner, unk_token="[UNK]", cls_token="[CLS]", sep_token="[SEP]"
    )
    text = "  hello 🌱!\nworld\t" * 25
    chunks = chunk_passages([_passage("issue-1-body", text)], tokenizer, max_tokens=8)
    assert "".join(chunk.text for chunk in chunks) == text
    assert all(len(tokenizer.encode(chunk.text)) <= 8 for chunk in chunks)


def test_derived_snapshot_verifies_hashes_and_preserves_raw(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    records = {
        "issues.json": [{"number": 1}],
        "comments.json": [],
        "passages.json": [_passage("issue-1-body", "x" * 300).model_dump(mode="json")],
    }
    for name, payload in records.items():
        (source / name).write_text(json.dumps(payload), encoding="utf-8")
    hashes = {name: hashlib.sha256((source / name).read_bytes()).hexdigest() for name in records}
    (source / "snapshot_manifest.json").write_text(json.dumps({
        "repository": "owner/repo",
        "collected_at_utc": "2026-01-01T00:00:00Z",
        "issue_count": 1,
        "comment_count": 0,
        "passage_count": 1,
        "sha256": hashes,
    }), encoding="utf-8")
    original_files = {file.name: file.read_bytes() for file in source.iterdir()}
    output = tmp_path / "derived"

    result = create_chunked_snapshot(
        source, output, CharacterTokenizer(), model_name="test-model", model_revision="test-revision", max_tokens=255
    )
    assert result["split_passage_count"] == 1
    assert result["passage_count"] == 2
    assert result["source_sha256"] == hashes
    assert original_files == {file.name: file.read_bytes() for file in source.iterdir()}
    for name, digest in result["sha256"].items():
        assert hashlib.sha256((output / name).read_bytes()).hexdigest() == digest
    with pytest.raises(FileExistsError):
        create_chunked_snapshot(
            source, output, CharacterTokenizer(), model_name="test-model", model_revision="test-revision", max_tokens=255
        )


def test_derived_snapshot_rejects_modified_source(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    (source / "snapshot_manifest.json").write_text(json.dumps({
        "repository": "owner/repo", "collected_at_utc": "2026-01-01T00:00:00Z",
        "sha256": {"issues.json": "incorrect", "comments.json": "incorrect", "passages.json": "incorrect"},
    }), encoding="utf-8")
    for name in ("issues.json", "comments.json", "passages.json"):
        (source / name).write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="hash mismatch"):
        create_chunked_snapshot(
            source, tmp_path / "derived", CharacterTokenizer(),
            model_name="test-model", model_revision="test-revision", max_tokens=255,
        )
