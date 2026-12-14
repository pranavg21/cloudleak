"""Benchmark exports should accept ordinary apostrophes in destination paths."""

import gzip

from scripts.benchmark import generate


def test_generate_to_quoted_path(tmp_path):
    path = tmp_path / "Ann's costs.csv.gz"
    generate(path, 1)
    with gzip.open(path, "rt", encoding="utf-8") as data:
        assert len(data.readlines()) == 2
