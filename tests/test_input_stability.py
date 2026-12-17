"""A file that changes after it was fingerprinted must stop the run.

The report records each input's SHA-256. If the file changes before DuckDB has finished reading it (for
example, a sync job still writing), the hash and the totals would describe different data.
"""

from __future__ import annotations

import os

import pytest

import cloudleak.engine as engine
from cloudleak.cli import main
from cloudleak.engine import Workspace
from cloudleak.errors import InputError
from tests.conftest import AWS_COLS, aws_month, aws_row, write_csv


def export(tmp_path, name="cur.csv"):
    return write_csv(tmp_path / name, AWS_COLS, aws_month([aws_row()], days=31))


def truncate_half(path):
    lines = path.read_text().splitlines(keepends=True)
    path.write_text("".join(lines[: len(lines) // 2]))


def same_size_rewrite(path):
    text = path.read_text()
    path.write_text(text.replace("2.304", "9.304"))


def swap_by_rename(path):
    replacement = path.with_name("replacement.tmp")
    replacement.write_bytes(path.read_bytes())
    os.replace(replacement, path)


def same_size_rewrite_restoring_mtime(path):
    before = path.stat()
    same_size_rewrite(path)
    os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))


def after_discovery(monkeypatch, change):
    original = engine.discover

    def discover_then_change(*args, **kwargs):
        found = original(*args, **kwargs)
        for source in found.files:
            change(source.path)
        return found
    monkeypatch.setattr(engine, "discover", discover_then_change)


CHANGES = [truncate_half, same_size_rewrite, swap_by_rename]
if os.name == "posix":  # ctime is the inode change time only on POSIX
    CHANGES.append(same_size_rewrite_restoring_mtime)


@pytest.mark.parametrize("change", CHANGES, ids=lambda f: f.__name__)
def test_file_changed_between_hashing_and_reading_exits_2(tmp_path, monkeypatch, capsys, change):
    path = export(tmp_path)
    after_discovery(monkeypatch, change)
    assert main(["doctor", str(path)]) == 2
    err = capsys.readouterr().err
    assert "cur.csv" in err and "changed while" in err


def test_file_changed_after_it_was_loaded_but_before_loading_ended(tmp_path, monkeypatch):
    first = export(tmp_path, "a.csv")
    export(tmp_path, "b.csv")
    original = Workspace._load

    def load_then_change_the_first(self, src, bases):
        loaded = original(self, src, bases)
        if src.path.name == "b.csv":
            same_size_rewrite(first)
        return loaded
    monkeypatch.setattr(Workspace, "_load", load_then_change_the_first)
    with pytest.raises(InputError, match=r"a\.csv: changed while"):
        Workspace([tmp_path])


def test_read_error_caused_by_a_concurrent_change_names_the_change(tmp_path, monkeypatch):
    path = export(tmp_path)

    def cut_mid_line(p):
        data = p.read_bytes()
        p.write_bytes(data[: len(data) // 2 + 7])
    after_discovery(monkeypatch, cut_mid_line)
    with pytest.raises(InputError, match=r"cur\.csv: changed while"):
        Workspace([path])


def test_unchanged_inputs_load(tmp_path):
    path = export(tmp_path)
    with Workspace([path]) as ws:
        assert ws.scalar("SELECT count(*) FROM li") == 31
