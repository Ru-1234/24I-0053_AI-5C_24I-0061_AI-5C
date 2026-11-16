# data/

| Path | What | In git? |
|---|---|---|
| `master/*.csv` | Master dataset **master_release_v1**: one CSV per table, 342 MB, as released by the course staff. Not edited by us. | No (too large; git-ignored) |
| `master/CHECKSUMS.txt` | SHA-256 of every CSV, published with the release. `python -m src.main check` verifies against it. | Yes |
| `master/README.md` | The release notes from the course staff. | Yes |
| `DATASET_VERSION.txt` | Version used and the SHA-256 we computed for every file (`python -m src.main record-version --version master_release_v1`). | Yes |

To reproduce: unzip `master-dataset.zip` into `data/master/`, then run `python -m src.main check`.
Expected output: `CHECKSUM OK`, 3,622 cases (S 1,429, M 1,461, L 440, X 292), 0 issues.
