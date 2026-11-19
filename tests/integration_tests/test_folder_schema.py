from pathlib import Path
from struct import pack
from typing import TYPE_CHECKING
from typing import Literal
from zlib import compress
from zlib import decompress

import pytest
from pydantic import JsonValue
from pydantic import TypeAdapter

from gridiron_playbook import _native
from gridiron_playbook.block import block_waypoints
from gridiron_playbook.play import GridironLastDrawnPlay
from gridiron_playbook.play import GridironPlay
from gridiron_playbook.playbook_document import GridironPlaybook
from gridiron_playbook.playbook_document import GridironPlaybookProperties
from gridiron_playbook.playbook_document import playbook_to_json
from gridiron_playbook.playbook_document import playbook_to_sav
from gridiron_playbook.playbook_document import sav_to_playbook
from gridiron_playbook.quickshare.codec import Precision
from gridiron_playbook.quickshare.codec import decode_share
from gridiron_playbook.quickshare.codec import encode_share
from gridiron_playbook.quickshare.snapshot import ShareSnapshot


if TYPE_CHECKING:
    from gridiron_playbook.route import GridironRoute


_FIXTURES = Path(__file__).parents[2] / "rust" / "core" / "tests" / "fixtures"
_JSON = TypeAdapter(JsonValue)
_STRINGS = TypeAdapter(dict[str, str])
_INVALID_SHARE = "Quickshare|folder|Folder"


@pytest.fixture
def folder_document() -> str:
    return (_FIXTURES / "folders.json").read_text(encoding="utf-8")


@pytest.fixture
def folder_book(folder_document: str) -> GridironPlaybook:
    return GridironPlaybook.model_validate_json(folder_document)


@pytest.fixture
def folder_snapshot(folder_book: GridironPlaybook) -> ShareSnapshot:
    return ShareSnapshot(
        version=1,
        kind="folder",
        folder="Free Safety Deep",
        folders=("Free Safety Deep", "Free Safety Deep/example"),
        plays=folder_book.root.properties.custom_plays[:2],
    )


@pytest.fixture
def sparse_folder_book(folder_book: GridironPlaybook) -> GridironPlaybook:
    play: GridironPlay = folder_book.root.properties.custom_plays[0].model_copy(update={"folder": "A/B/C"})
    properties: GridironPlaybookProperties = folder_book.root.properties.model_copy(
        update={"custom_plays": (play,), "folders": ("A/B",)}
    )
    return folder_book.model_copy(update={"root": folder_book.root.model_copy(update={"properties": properties})})


def test_playbook_to_json_with_new_schema(folder_document: str, folder_book: GridironPlaybook) -> None:
    assert _JSON.validate_json(playbook_to_json(folder_book)) == _JSON.validate_json(folder_document)


def test_playbook_to_json_with_legacy_schema(custom_plays_json: str) -> None:
    book: GridironPlaybook = GridironPlaybook.model_validate_json(custom_plays_json)
    assert _JSON.validate_json(playbook_to_json(book)) == _JSON.validate_json(custom_plays_json)


def test_playbook_to_sav_with_new_schema(folder_book: GridironPlaybook) -> None:
    restored: GridironPlaybook = sav_to_playbook(playbook_to_sav(folder_book))
    assert restored.root == folder_book.root


@pytest.mark.parametrize("model", [GridironPlay, GridironLastDrawnPlay])
def test_play_schema_with_folder_metadata(model: type[GridironPlay] | type[GridironLastDrawnPlay]) -> None:
    play: GridironPlay | GridironLastDrawnPlay = model(
        FormationName_0="F", PlayName_0="P", Routes_0=(), Folder_0="A/B", bBestPlay_0=True
    )
    assert (play.folder, play.is_best) == ("A/B", True)


@pytest.mark.parametrize("model", [GridironPlay, GridironLastDrawnPlay])
@pytest.mark.parametrize("field", ["Folder_0", "bBestPlay_0"])
def test_play_schema_with_absent_metadata(model: type[GridironPlay] | type[GridironLastDrawnPlay], field: str) -> None:
    play: GridironPlay | GridironLastDrawnPlay = model(FormationName_0="F", PlayName_0="P", Routes_0=())
    assert field not in play.model_dump(by_alias=True, exclude_unset=True)


def test_playbook_to_sav_with_legacy_metadata_edit(custom_plays_json: str) -> None:
    original: GridironPlaybook = GridironPlaybook.model_validate_json(custom_plays_json)
    play: GridironPlay = original.root.properties.custom_plays[0].model_copy(update={"folder": "A/B", "is_best": True})
    properties: GridironPlaybookProperties = original.root.properties.model_copy(
        update={"custom_plays": (play,), "folders": ("A", "A/B")}
    )
    edited: GridironPlaybook = original.model_copy(
        update={"root": original.root.model_copy(update={"properties": properties})}
    )
    restored: GridironPlaybook = sav_to_playbook(playbook_to_sav(edited))
    assert (restored.root.properties.folders, restored.root.properties.custom_plays) == (("A", "A/B"), (play,))


@pytest.mark.parametrize("precision", list(Precision))
def test_encode_share_with_folder_python_roundtrip(folder_snapshot: ShareSnapshot, precision: Precision) -> None:
    encoded: bytes = encode_share(folder_snapshot, precision)
    assert decode_share(encoded) == folder_snapshot


@pytest.mark.parametrize("precision", list(Precision))
def test_encode_folder_share_with_python_wire(
    folder_document: str, folder_snapshot: ShareSnapshot, precision: Precision
) -> None:
    native: bytes = _native.encode_folder_share(folder_document, folder_snapshot.folder, precision.value)
    assert decompress(native) == decompress(encode_share(folder_snapshot, precision))


@pytest.mark.parametrize("precision", list(Precision))
def test_import_share_with_python_folder_file(folder_snapshot: ShareSnapshot, precision: Precision) -> None:
    result: dict[str, str] = _STRINGS.validate_json(
        _native.import_share(_native.new_document(), encode_share(folder_snapshot, precision))
    )
    imported = GridironPlaybook.model_validate_json(result["document"])
    assert imported.root.properties.custom_plays == folder_snapshot.plays


@pytest.mark.parametrize("precision", list(Precision))
def test_encode_share_with_playbook_metadata(
    folder_document: str, folder_book: GridironPlaybook, precision: Precision
) -> None:
    snapshot = ShareSnapshot(
        version=1,
        kind="playbook",
        plays=folder_book.root.properties.custom_plays,
        folders=folder_book.root.properties.folders,
    )
    native: bytes = _native.encode_share(folder_document, "[0,1,2]", "playbook", precision.value)
    assert decompress(native) == decompress(encode_share(snapshot, precision))


@pytest.mark.parametrize("precision", list(Precision))
def test_encode_share_with_sparse_folder_table_python_wire(
    sparse_folder_book: GridironPlaybook, precision: Precision
) -> None:
    properties: GridironPlaybookProperties = sparse_folder_book.root.properties
    snapshot: ShareSnapshot = ShareSnapshot(
        version=1, kind="playbook", plays=properties.custom_plays, folders=properties.folders
    )
    native: bytes = _native.encode_share(playbook_to_json(sparse_folder_book), "[0]", "playbook", precision.value)
    assert decompress(native) == decompress(encode_share(snapshot, precision))


@pytest.mark.parametrize("precision", list(Precision))
def test_encode_folder_share_with_sparse_folder_table_python_wire(
    sparse_folder_book: GridironPlaybook, precision: Precision
) -> None:
    properties: GridironPlaybookProperties = sparse_folder_book.root.properties
    snapshot: ShareSnapshot = ShareSnapshot(
        version=1, kind="folder", folder="A/B", plays=properties.custom_plays, folders=properties.folders
    )
    native: bytes = _native.encode_folder_share(playbook_to_json(sparse_folder_book), "A/B", precision.value)
    assert decompress(native) == decompress(encode_share(snapshot, precision))


def test_import_share_with_folder_merge(
    folder_document: str, folder_snapshot: ShareSnapshot, folder_book: GridironPlaybook
) -> None:
    result: dict[str, str] = _STRINGS.validate_json(
        _native.import_share(folder_document, encode_share(folder_snapshot))
    )
    imported = GridironPlaybook.model_validate_json(result["document"])
    assert imported.root.properties.custom_plays == (*folder_snapshot.plays, *folder_book.root.properties.custom_plays)


def test_import_share_with_empty_folder(folder_document: str, folder_book: GridironPlaybook) -> None:
    snapshot = ShareSnapshot(version=1, kind="folder", folder="New/Empty", folders=("New/Empty",), plays=())
    result: dict[str, str] = _STRINGS.validate_json(_native.import_share(folder_document, encode_share(snapshot)))
    imported = GridironPlaybook.model_validate_json(result["document"])
    assert imported.root.properties.folders == (*folder_book.root.properties.folders, "New", "New/Empty")


@pytest.mark.parametrize("folder", ["Empty", "Free Safety Deep/example"])
def test_encode_folder_share_with_subtree_boundaries(folder_document: str, folder: str) -> None:
    snapshot = decode_share(_native.encode_folder_share(folder_document, folder, "exact"))
    assert snapshot.folders == (folder,)


@pytest.mark.parametrize("precision", list(Precision))
def test_encode_share_with_empty_folder(precision: Precision) -> None:
    snapshot = ShareSnapshot(version=1, kind="folder", folder="A", folders=("A", "A/Empty"), plays=())
    assert decode_share(encode_share(snapshot, precision)) == snapshot


@pytest.mark.parametrize("path", ["\ufeff", "\x1c"])
def test_import_share_with_unicode_folder_path(path: str) -> None:
    snapshot: ShareSnapshot = ShareSnapshot(version=1, kind="folder", folder=path, folders=(path,), plays=())
    result: dict[str, str] = _STRINGS.validate_json(
        _native.import_share(_native.new_document(), encode_share(snapshot))
    )
    imported: GridironPlaybook = GridironPlaybook.model_validate_json(result["document"])
    assert imported.root.properties.folders == (path,)


@pytest.mark.parametrize("precision", list(Precision))
def test_encode_share_with_unchanged_legacy_wire(precision: Precision) -> None:
    original: bytes = (_FIXTURES / "quickshare" / f"ties_{precision.value}.gridironshare").read_bytes()
    exact: bytes = (_FIXTURES / "quickshare" / "ties_exact.gridironshare").read_bytes()
    assert decompress(encode_share(decode_share(exact), precision)) == decompress(original)


@pytest.mark.parametrize("precision", list(Precision))
def test_decode_share_with_legacy_compression(precision: Precision) -> None:
    original: bytes = (_FIXTURES / "quickshare" / f"ties_{precision.value}.gridironshare").read_bytes()
    exact: bytes = (_FIXTURES / "quickshare" / "ties_exact.gridironshare").read_bytes()
    assert decode_share(encode_share(decode_share(exact), precision)) == decode_share(original)


@pytest.mark.parametrize("precision", list(Precision))
def test_encode_share_with_folder_block_wire(folder_book: GridironPlaybook, precision: Precision) -> None:
    play: GridironPlay = folder_book.root.properties.custom_plays[0]
    route: GridironRoute = play.routes[0]
    blocked: GridironRoute = route.model_copy(
        update={"points": (*route.points, *block_waypoints(route.points, 1, None))}
    )
    play = play.model_copy(update={"routes": (blocked,)})
    properties: GridironPlaybookProperties = folder_book.root.properties.model_copy(update={"custom_plays": (play,)})
    document: GridironPlaybook = folder_book.model_copy(
        update={"root": folder_book.root.model_copy(update={"properties": properties})}
    )
    snapshot: ShareSnapshot = ShareSnapshot(version=1, kind="play", plays=(play,))
    native: bytes = _native.encode_share(playbook_to_json(document), "[0]", "play", precision.value)
    assert decompress(native) == decompress(encode_share(snapshot, precision))


def test_encode_share_with_exact_folder_block_bits(folder_snapshot: ShareSnapshot) -> None:
    play: GridironPlay = folder_snapshot.plays[0]
    route: GridironRoute = play.routes[0]
    route = route.model_copy(update={"points": tuple(point.model_copy(update={"z": -0.0}) for point in route.points)})
    blocked: GridironRoute = route.model_copy(
        update={"points": (*route.points, *block_waypoints(route.points, 1, None))}
    )
    snapshot: ShareSnapshot = ShareSnapshot(
        version=1, kind="play", plays=(play.model_copy(update={"routes": (blocked,)}),)
    )
    restored: GridironRoute = decode_share(encode_share(snapshot)).plays[0].routes[0]
    assert b"".join(pack("<ddd", point.x, point.y, point.z) for point in restored.points) == b"".join(
        pack("<ddd", point.x, point.y, point.z) for point in blocked.points
    )


@pytest.mark.parametrize(
    "raw",
    [
        b"GQS\x03\x02\x00\x01\x01A\x00\x00",
        b"GQS\x03\x02\x00\x02\x01A\x01A\x01\x00",
        b"GQS\x03\x02\x00\x02\x01A\x01B\x01\x00",
        b"GQS\x03\x00\x01\x01F\x01\x01A\x00\x01\x00\x01P\x02\x00\x00",
        b"GQS\x03\x00\x01\x01F\x01\x01A\x00\x01\x00\x01P\x01\x02\x00",
        b"GQS\x03\x00\x01\x01F\x01\x01A\x01\x01\x00\x01P\x01\x00\x00",
        b"GQS\x03\x02\x00\x01\x01A\x01\x01\x00\x01P\x01\x00\x00",
        b"GQS\x03\x02\x00\x01\x02\xc2\x85\x01\x00",
    ],
    ids=[
        "absent-root",
        "duplicate-folder",
        "outside-root",
        "unknown-folder",
        "unknown-flags",
        "root-on-play",
        "empty-formations-with-play",
        "unicode-whitespace-folder",
    ],
)
@pytest.mark.parametrize("decoder", ["python", "native"])
def test_decode_share_with_invalid_folder_metadata(raw: bytes, decoder: Literal["python", "native"]) -> None:
    if decoder == "native":
        with pytest.raises(_native.CoreError):
            _ = _native.inspect_share(compress(raw))
    else:
        with pytest.raises(ValueError, match=_INVALID_SHARE):
            _ = decode_share(compress(raw))
