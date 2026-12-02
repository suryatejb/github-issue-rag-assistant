# Frozen evaluation data

The following paths are local workspace assets and are intentionally not committed. Snapshot manifests record source/derived file hashes, counts, and dates; they do not record ZIP archive names or ZIP hashes. No snapshot ZIP was present in the repository workspace when this file was prepared, so no archive was created and a ZIP SHA-256 is unavailable.

| Asset | Local folder path | ZIP file / SHA-256 | Issues | Comments | Passages | Collection date (UTC) |
|---|---|---|---:|---:|---:|---|
| Raw snapshot | `data\snapshots\Textualize_textual\20261130T221009.709454Z` | Not present / unavailable | 1,000 | 3,749 | 4,749 | 2026-11-30T22:10:09.709454Z |
| Chunked snapshot | `data\derived_snapshots\Textualize_textual\20261130T221009.709454Z-minilm-l6-v2-255` | Not present / unavailable | 1,000 | 3,749 | 8,055 | 2026-11-30T22:10:09.709454Z |
| Sentence-transformers semantic index | `data\derived_snapshots\Textualize_textual\20261130T221009.709454Z-minilm-l6-v2-255\semantic_index.json` | Not present / unavailable | 1,000* | 3,749* | 8,055 | 2026-11-30T22:10:09.709454Z |

The index is stored inside the chunked snapshot directory. Its manifest identifies `sentence-transformers/all-MiniLM-L6-v2`, revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`, and 8,055 indexed passages. Asterisked issue/comment counts are inherited from the chunked snapshot manifest; the index manifest itself records only its passage count.

| Manifest / asset | SHA-256 recorded or verified |
|---|---|
| Raw `snapshot_manifest.json` | `50560f554a487d2a93b8434335466a353d39ecc62d249064a6e69e3b6b3ce447` |
| Chunked `snapshot_manifest.json` | `c020b05ad33e66d24dec6b6f335d17266e47b0ba733bc56d36e9a2a554391373` |
| `evaluation\textual_1000_v2_index_manifest.json` | `10664691aa067042e6b4f27f56dcb5aad79d03f65b36af27ac2e056cc7a3fd13` |
| `semantic_index.json` | `431065724d478e532710c357ad7e69d3b8ee3b995644b62a60eb104a2c1cf08c` |

For data-file hashes (`issues.json`, `comments.json`, and `passages.json`), see the raw and chunked `snapshot_manifest.json` files and `evaluation\textual_1000_v2_provenance.json`. Keep the snapshots and index outside Git; do not add their folders or ZIP archives to a commit.
