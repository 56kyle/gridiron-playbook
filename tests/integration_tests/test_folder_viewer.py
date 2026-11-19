import json
import shutil
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING
from typing import Literal
from zlib import compress

import pytest

from gridiron_playbook.block import block_waypoints
from gridiron_playbook.playbook_document import GridironPlaybook
from gridiron_playbook.quickshare.codec import Precision
from gridiron_playbook.quickshare.codec import encode_share
from gridiron_playbook.quickshare.snapshot import ShareSnapshot


if TYPE_CHECKING:
    from collections.abc import Callable

    from gridiron_playbook.play import GridironPlay
    from gridiron_playbook.route import GridironRoute


_PROJECT = Path(__file__).parents[2]


@pytest.fixture
def javascript_decoder() -> "Callable[[bytes], subprocess.CompletedProcess[str]]":
    executable: str | None = shutil.which("node")
    if executable is None:
        pytest.skip("The standalone viewer integration requires Node.js.")
    decoder: Path = _PROJECT / "src" / "gridiron_playbook" / "quickshare" / "decode.js"
    script: str = (
        f"import {{decodeShare}} from {json.dumps(decoder.as_uri())};\n"
        "let input = ''; process.stdin.setEncoding('utf8');\n"
        "for await (const chunk of process.stdin) input += chunk;\n"
        "process.stdout.write(JSON.stringify(await decodeShare(new Uint8Array(Buffer.from(input, 'hex')))));\n"
    )

    def decode(payload: bytes) -> subprocess.CompletedProcess[str]:
        return subprocess.run(  # noqa: S603 - Fixed repository decoder; payload bytes use stdin.
            [executable, "--input-type=module", "--eval", script],
            input=payload.hex(),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
            timeout=30,
        )

    return decode


@pytest.mark.parametrize("precision", list(Precision))
@pytest.mark.parametrize("content", ["plays", "empty", "block"])
def test_decode_share_with_standalone_folder_viewer(
    javascript_decoder: "Callable[[bytes], subprocess.CompletedProcess[str]]",
    precision: Precision,
    content: Literal["plays", "empty", "block"],
) -> None:
    document: str = (_PROJECT / "rust" / "core" / "tests" / "fixtures" / "folders.json").read_text(encoding="utf-8")
    book: GridironPlaybook = GridironPlaybook.model_validate_json(document)
    plays: tuple[GridironPlay, ...] = () if content == "empty" else book.root.properties.custom_plays[:2]
    if content == "block":
        first: GridironPlay = book.root.properties.custom_plays[0]
        route: GridironRoute = first.routes[0]
        blocked: GridironRoute = route.model_copy(
            update={"points": (*route.points, *block_waypoints(route.points, 1, None))}
        )
        plays = (first.model_copy(update={"routes": (blocked,)}),)
    snapshot: ShareSnapshot = ShareSnapshot(
        version=1,
        kind="folder",
        folder="Free Safety Deep",
        folders=("Free Safety Deep", "Free Safety Deep/example"),
        plays=plays,
    )
    result: subprocess.CompletedProcess[str] = javascript_decoder(encode_share(snapshot, precision))
    result.check_returncode()
    assert ShareSnapshot.model_validate_json(result.stdout) == snapshot


@pytest.mark.parametrize("path", ["\ufeff", "\x1c"])
def test_decode_share_with_standalone_unicode_folder(
    javascript_decoder: "Callable[[bytes], subprocess.CompletedProcess[str]]", path: str
) -> None:
    snapshot: ShareSnapshot = ShareSnapshot(version=1, kind="folder", folder=path, folders=(path,), plays=())
    result: subprocess.CompletedProcess[str] = javascript_decoder(encode_share(snapshot))
    result.check_returncode()
    assert ShareSnapshot.model_validate_json(result.stdout) == snapshot


@pytest.mark.parametrize(
    "raw",
    [
        b"GQS\x03\x02\x00\x01\x01A\x00\x00",
        b"GQS\x03\x02\x00\x02\x01A\x01A\x01\x00",
        b"GQS\x03\x02\x00\x02\x01A\x01B\x01\x00",
        b"GQS\x03\x00\x01\x01F\x01\x01A\x00\x01\x00\x01P\x02\x00\x00",
        b"GQS\x03\x00\x01\x01F\x01\x01A\x00\x01\x00\x01P\x01\x02\x00",
        b"GQS\x03\x02\x00\x01\x02\xc2\x85\x01\x00",
    ],
    ids=[
        "absent-root",
        "duplicate-folder",
        "outside-root",
        "unknown-folder",
        "unknown-flags",
        "unicode-whitespace-folder",
    ],
)
def test_decode_share_with_invalid_standalone_folder_metadata(
    javascript_decoder: "Callable[[bytes], subprocess.CompletedProcess[str]]", raw: bytes
) -> None:
    result: subprocess.CompletedProcess[str] = javascript_decoder(compress(raw))
    assert result.returncode != 0
