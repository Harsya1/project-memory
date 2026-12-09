#!/usr/bin/env python3
"""Shared cross-OS directory link helpers (POSIX symlink, Windows NTFS Junction, UNC copy fallback)."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

FILE_ATTRIBUTE_REPARSE_POINT = 0x400


def is_unc_path(path: Path) -> bool:
    raw = str(path)
    return raw.startswith("\\\\") or (os.name == "nt" and raw.startswith("//"))


def is_link_or_junction(path: Path) -> bool:
    """Return True if path is a symlink or a Windows NTFS directory junction."""
    if path.is_symlink():
        return True
    isjunction = getattr(os.path, "isjunction", None)
    if isjunction is not None:
        try:
            if isjunction(path):
                return True
        except OSError:
            pass
    if os.name == "nt":
        try:
            return bool(os.lstat(path).st_file_attributes & FILE_ATTRIBUTE_REPARSE_POINT)
        except (OSError, AttributeError):
            return False
    return False


def is_dangling_link(path: Path) -> bool:
    return is_link_or_junction(path) and not path.exists()


def read_link_target(path: Path) -> str:
    try:
        return os.readlink(path)
    except OSError:
        try:
            return str(path.resolve())
        except OSError:
            return "<unreadable>"


def link_matches_target(dest: Path, expected_target: Path) -> bool:
    if not is_link_or_junction(dest) or not dest.exists():
        return False
    try:
        return dest.resolve() == expected_target.resolve()
    except OSError:
        return False


def create_dir_link(dest: Path, target: Path, link_target_str: str | None = None) -> str:
    """Create a directory symlink (or Windows NTFS junction / UNC copy fallback).

    Returns one of: "symlink", "junction", "copy".
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    abs_target = target.resolve()

    if os.name != "nt":
        os.symlink(link_target_str or str(abs_target), str(dest))
        return "symlink"

    if is_unc_path(abs_target) or is_unc_path(dest):
        shutil.copytree(abs_target, dest)
        return "copy"

    try:
        os.symlink(link_target_str or str(abs_target), str(dest), target_is_directory=True)
        return "symlink"
    except OSError:
        res = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(dest), str(abs_target)],
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode == 0:
            return "junction"
        detail = (res.stderr or res.stdout).strip() or f"exit {res.returncode}"
        raise OSError(f"Failed to create symlink or NTFS junction at {dest}: {detail}")


def remove_link_safely(path: Path) -> None:
    """Remove a symlink or Windows NTFS junction without ever touching target contents."""
    if not is_link_or_junction(path):
        raise ValueError(f"Refusing to remove non-link path: {path}")
    if os.name == "nt":
        try:
            path.rmdir()
            return
        except OSError:
            pass
    path.unlink()
