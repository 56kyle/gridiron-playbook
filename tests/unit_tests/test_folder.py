from typing import Literal

import pytest
from pydantic import ValidationError

from gridiron_playbook.folder import MAX_FOLDERS
from gridiron_playbook.folder import FolderCapacityError
from gridiron_playbook.folder import InvalidFolderError
from gridiron_playbook.folder import folder_contains
from gridiron_playbook.folder import include_folder
from gridiron_playbook.folder import validate_folder_path
from gridiron_playbook.play import GridironPlay
from gridiron_playbook.quickshare.snapshot import ShareSnapshot


@pytest.mark.parametrize(
    "path", ["Free Safety Deep", "Free Safety Deep/example", "Trébol/左 🏈", "a" * 1024, "\ufeff", "\x1c"]
)
def test_validate_folder_path_with_valid(path: str) -> None:
    validate_folder_path(path)


@pytest.mark.parametrize(
    "path", ["", " ", "/A", "A/", "A//B", "A/ /B", ".", "A/..", "A\0", "\ud800", "a" * 1025, "\x85"]
)
def test_validate_folder_path_with_invalid(path: str) -> None:
    with pytest.raises(InvalidFolderError):
        validate_folder_path(path)


@pytest.mark.parametrize(
    ("parent", "path", "expected"),
    [("A", "A", True), ("A", "A/B", True), ("A", "AB", False), ("A", "a/B", False), ("A/B", "A", False)],
)
def test_folder_contains(parent: str, path: str, expected: bool) -> None:
    assert folder_contains(parent, path) is expected


@pytest.mark.parametrize(
    ("path", "root", "expected"),
    [
        ("A/B/C", "", ["Existing", "A", "A/B", "A/B/C"]),
        ("A/B/C", "A/B", ["Existing", "A/B", "A/B/C"]),
        ("", "", ["Existing"]),
    ],
)
def test_include_folder_with_parent_inference(path: str, root: str, expected: list[str]) -> None:
    folders: list[str] = ["Existing"]
    include_folder(folders, path, root)
    assert folders == expected


def test_include_folder_with_existing_path() -> None:
    folders: list[str] = ["A", "A/B"]
    include_folder(folders, "A/B")
    assert folders == ["A", "A/B"]


def test_include_folder_with_outside_root() -> None:
    with pytest.raises(InvalidFolderError):
        include_folder([], "AB", "A")


def test_include_folder_with_capacity() -> None:
    folders: list[str] = [f"Folder {index}" for index in range(MAX_FOLDERS)]
    with pytest.raises(FolderCapacityError):
        include_folder(folders, "Next")


def test_include_folder_with_atomic_capacity_failure() -> None:
    folders: list[str] = [f"Folder {index}" for index in range(MAX_FOLDERS - 1)]
    original: list[str] = folders.copy()
    with pytest.raises(FolderCapacityError):
        include_folder(folders, "New/Child")
    assert folders == original


def test_include_folder_with_invalid_root() -> None:
    with pytest.raises(InvalidFolderError):
        include_folder([], "A/B", "A/")


@pytest.mark.parametrize("kind", ["play", "playbook"])
def test_share_snapshot_with_empty_nonfolder(kind: Literal["play", "playbook"]) -> None:
    with pytest.raises(ValidationError):
        _ = ShareSnapshot(version=1, kind=kind, plays=())


@pytest.mark.parametrize("folders", [("A", "A"), ("A", "B"), ()])
def test_share_snapshot_with_invalid_folder_table(folders: tuple[str, ...]) -> None:
    with pytest.raises(ValidationError):
        _ = ShareSnapshot(version=1, kind="folder", folder="A", folders=folders, plays=())


def test_share_snapshot_with_play_outside_root() -> None:
    play: GridironPlay = GridironPlay(FormationName_0="F", PlayName_0="P", Routes_0=(), Folder_0="AB")
    with pytest.raises(ValidationError):
        _ = ShareSnapshot(version=1, kind="folder", folder="A", folders=("A",), plays=(play,))


def test_share_snapshot_with_root_on_nonfolder() -> None:
    play: GridironPlay = GridironPlay(FormationName_0="F", PlayName_0="P", Routes_0=())
    with pytest.raises(ValidationError):
        _ = ShareSnapshot(version=1, kind="play", folder="A", folders=("A",), plays=(play,))


def test_folder_table_with_inferred_play_folders() -> None:
    play: GridironPlay = GridironPlay(FormationName_0="F", PlayName_0="P", Routes_0=(), Folder_0="A/B/C")
    snapshot: ShareSnapshot = ShareSnapshot(version=1, kind="folder", folder="A/B", folders=("A/B",), plays=(play,))
    assert snapshot.folder_table() == ("A/B", "A/B/C")


def test_folder_table_with_declared_order_and_empty_folders() -> None:
    snapshot: ShareSnapshot = ShareSnapshot(
        version=1, kind="folder", folder="A", folders=("A", "A/Empty", "A/B"), plays=()
    )
    assert snapshot.folder_table() == ("A", "A/Empty", "A/B")
