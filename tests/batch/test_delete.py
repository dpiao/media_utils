"""Exercise preview, deletion, and preservation through the CLI."""

from pathlib import Path

import pytest

from batch.app import main
from batch.delete import apply_deletions, plan_deletions


def test_preview_and_apply_preserve_tree(tmp_path, capsys):
    root = tmp_path / "media"
    nested = root / ".hidden" / "nested"
    nested.mkdir(parents=True)
    empty = root / "empty"
    empty.mkdir()
    (root / "clip.mp4").write_bytes(b"abc")
    (nested / ".metadata").write_bytes(b"12345")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "keep.txt").write_text("keep")
    (root / "linked-directory").symlink_to(outside, target_is_directory=True)
    (root / "linked-file").symlink_to(outside / "keep.txt")

    assert main(["delete-files", "--root", str(root)]) == 0
    preview = capsys.readouterr().out
    assert "DRY-RUN: 2 file(s)" in preview
    assert "8 bytes" in preview
    assert str(nested / ".metadata") in preview
    assert (root / "clip.mp4").exists()
    assert main(["delete-files", "--root", str(root), "--apply"]) == 0
    assert not (root / "clip.mp4").exists()
    assert not (nested / ".metadata").exists()
    assert nested.is_dir() and empty.is_dir() and root.is_dir()
    assert (root / "linked-file").is_symlink()
    assert (root / "linked-directory").is_symlink()
    assert (outside / "keep.txt").read_text() == "keep"


def test_changed_file_is_preserved(tmp_path):
    path = tmp_path / "clip.mp4"
    path.write_bytes(b"old")
    plan = plan_deletions(tmp_path)
    path.write_bytes(b"new content")
    with pytest.raises(OSError, match="changed since preview"):
        apply_deletions(tmp_path, plan)
    assert path.read_bytes() == b"new content"


def test_invalid_root_fails(tmp_path, capsys):
    assert main(["delete-files", "--root", str(tmp_path / "missing"), "--apply"]) == 2
    assert "Not a directory" in capsys.readouterr().err


def test_inaccessible_folder_does_not_abort_preview_or_apply(tmp_path, capsys, monkeypatch):
    import os
    import errno
    from batch import delete

    (tmp_path / "clip.mp4").write_bytes(b"abc")
    real_fwalk = os.fwalk

    def walk_with_denied_folder(root, **kwargs):
        kwargs["onerror"](PermissionError(errno.EPERM, "Operation not permitted", "TV"))
        yield from real_fwalk(root, **kwargs)

    monkeypatch.setattr(delete.os, "fwalk", walk_with_denied_folder)
    assert main(["delete-files", "--root", str(tmp_path)]) == 1
    out = capsys.readouterr()
    assert "clip.mp4" in out.out and "3 bytes" in out.out
    assert "TV" in out.err and "Incomplete" in out.err
    assert (tmp_path / "clip.mp4").exists()
    assert main(["delete-files", "--root", str(tmp_path), "--apply"]) == 1
    assert not (tmp_path / "clip.mp4").exists()
    assert tmp_path.is_dir()
