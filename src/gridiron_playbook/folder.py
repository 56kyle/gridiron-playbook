"""Module containing game folder identifiers for the gridiron_playbook package."""

import re


MAX_FOLDERS = 2_000
MAX_FOLDER_LENGTH = 1_024
_UNSAVABLE_CHARACTER = re.compile(r"[\x00\ud800-\udfff]")
_PATH_WHITESPACE = "\t\n\v\f\r \u0085\u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000"


class InvalidFolderError(ValueError):
    """A folder path is invalid or outside its selected root."""


class FolderCapacityError(ValueError):
    """A folder table exceeds the supported number of paths."""


def validate_folder_path(path: str) -> None:
    """Reject empty, ambiguous, or unsavable game folder paths."""
    if (
        len(path) > MAX_FOLDER_LENGTH
        or _UNSAVABLE_CHARACTER.search(path)
        or any(not part.strip(_PATH_WHITESPACE) or part in {".", ".."} for part in path.split("/"))
    ):
        raise InvalidFolderError("A folder path must contain valid names separated by slashes.")


def folder_contains(parent: str, path: str) -> bool:
    """Return whether a case-sensitive game folder contains the path."""
    return path == parent or path.startswith(parent + "/")


def include_folder(folders: list[str], path: str, root: str = "") -> None:
    """Append a folder and missing parents, stopping at the selected share root."""
    if not path:
        return
    validate_folder_path(path)
    if root:
        validate_folder_path(root)
        if not folder_contains(root, path):
            raise InvalidFolderError("A folder share cannot contain folders outside its root.")
    parts: list[str] = path.split("/")
    first: int = len(root.split("/")) if root else 1
    added: list[str] = []
    for length in range(first, len(parts) + 1):
        parent: str = "/".join(parts[:length])
        if parent not in folders:
            added.append(parent)
    if len(folders) + len(added) > MAX_FOLDERS:
        raise FolderCapacityError("A playbook exceeds the 2,000-folder limit.")
    folders.extend(added)
