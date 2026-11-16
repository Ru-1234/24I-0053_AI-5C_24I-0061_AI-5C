"""SHA-256 checks and the record of which master-dataset version was used."""
import hashlib
import os
from datetime import datetime

from .schema import SHEETS


def sha256_file(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def data_files(path):
    """The files that make up the dataset: the sheet CSVs of a folder, or the workbook itself."""
    if os.path.isdir(path):
        return [os.path.join(path, f"{s}.csv") for s in SHEETS
                if os.path.exists(os.path.join(path, f"{s}.csv"))]
    return [path]


def compute(path):
    """{file name: sha256} for every data file."""
    return {os.path.basename(p): sha256_file(p) for p in data_files(path)}


def parse_checksum_file(checksum_path):
    """Read 'sha256sum' style lines: '<hex>  <file name>'. A bare '<hex>' line maps to key None."""
    expected = {}
    with open(checksum_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            digest = parts[0].lower()
            name = os.path.basename(parts[-1].lstrip("*")) if len(parts) > 1 else None
            expected[name] = digest
    return expected


def verify(path, checksum_path):
    """Compare the data files with a published checksum file.

    Returns a list of problems (empty means every listed file matches). Files listed in the
    checksum file but absent locally are reported; a single bare hash is compared with the
    workbook (or, for a folder, with any file that matches it).
    """
    expected = parse_checksum_file(checksum_path)
    actual = compute(path)
    problems = []
    for name, digest in expected.items():
        if name is None:
            if digest not in actual.values():
                problems.append(f"no data file has the published SHA-256 {digest[:16]}...")
        elif name not in actual:
            if name.lower().endswith(".csv"):
                problems.append(f"{name} is listed in the checksum file but missing locally")
        elif actual[name] != digest:
            problems.append(f"{name}: SHA-256 {actual[name][:16]}... does not match published {digest[:16]}...")
    return problems


def write_version_record(path, version, out_path):
    """Write data/DATASET_VERSION.txt: version, date and the SHA-256 of every file used."""
    lines = [
        "# LIFELINE master dataset used for Iteration 2",
        f"version: {version}",
        f"recorded: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"source: {os.path.basename(os.path.abspath(path))}",
        "",
        "# sha256  file",
    ]
    lines += [f"{d}  {n}" for n, d in sorted(compute(path).items())]
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return out_path
