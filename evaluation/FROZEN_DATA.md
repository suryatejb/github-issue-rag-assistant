# Frozen evaluation data

The following paths are local workspace assets and are intentionally not committed. The ZIP archives are stored outside the repository at **[WRITE THE LOCATION HERE]**. Their names and SHA-256 values were supplied by the user; the ZIPs were not available here for independent verification. Snapshot manifests record source/derived file hashes, counts, and dates, not ZIP hashes.

| Asset | Local folder path | ZIP file / SHA-256 | Issues | Comments | Passages | Collection date (UTC) |
|---|---|---|---:|---:|---:|---|
| Raw snapshot | `data\snapshots\Textualize_textual\20261130T221009.709454Z` | `textual-snapshot-1000-20261130.zip` / `fbd17e9d43e2c9392aaddd97eb9486251fe87e621db5399add92d554f5989935` | 1,000 | 3,749 | 4,749 | 2026-11-30T22:10:09.709454Z |
| Chunked snapshot | `data\derived_snapshots\Textualize_textual\20261130T221009.709454Z-minilm-l6-v2-255` | `textual-chunked-20261130-minilm.zip` / `26b10d708d234a7b54a832e6bf0703081e72e6b16817130923b8ca82973afe4c` | 1,000 | 3,749 | 8,055 | 2026-11-30T22:10:09.709454Z |
| Sentence-transformers semantic index | `data\derived_snapshots\Textualize_textual\20261130T221009.709454Z-minilm-l6-v2-255\semantic_index.json` | `textual-1000-semantic-index-20261130.zip` / `ca1adf689e1b2f978856dfd1bdfb0063c5a1ef601ddb77fb21d2b6e974dafb98` | 1,000* | 3,749* | 8,055 | 2026-11-30T22:10:09.709454Z |

The index is stored inside the chunked snapshot directory. Its manifest identifies `sentence-transformers/all-MiniLM-L6-v2`, revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`, and 8,055 indexed passages. Asterisked issue/comment counts are inherited from the chunked snapshot manifest; the index manifest itself records only its passage count.

| Manifest / asset | SHA-256 recorded or verified |
|---|---|
| Raw `snapshot_manifest.json` | `50560f554a487d2a93b8434335466a353d39ecc62d249064a6e69e3b6b3ce447` |
| Chunked `snapshot_manifest.json` | `c020b05ad33e66d24dec6b6f335d17266e47b0ba733bc56d36e9a2a554391373` |
| `evaluation\textual_1000_v2_index_manifest.json` | `10664691aa067042e6b4f27f56dcb5aad79d03f65b36af27ac2e056cc7a3fd13` |
| `semantic_index.json` | `431065724d478e532710c357ad7e69d3b8ee3b995644b62a60eb104a2c1cf08c` |

For data-file hashes (`issues.json`, `comments.json`, and `passages.json`), see the raw and chunked `snapshot_manifest.json` files and `evaluation\textual_1000_v2_provenance.json`. Keep the snapshots and index outside Git; do not add their folders or ZIP archives to a commit.
