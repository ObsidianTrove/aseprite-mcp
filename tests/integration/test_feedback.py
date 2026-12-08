"""The tools an agent uses to check and correct its own work."""

from __future__ import annotations

import base64
import struct
from pathlib import Path
from typing import Any

import pytest

from .support import ASEPRITE_AVAILABLE, PALETTE, Client, png_size

pytestmark = [
    pytest.mark.integration,
    pytest.mark.anyio,
    pytest.mark.skipif(
        not ASEPRITE_AVAILABLE, reason="Aseprite not found; set ASEPRITE_PATH to run"
    ),
]

RED, GREEN = PALETTE[2], PALETTE[6]


async def make_dots(client: Client, path: Path, **create: Any) -> None:
    """4x4, two frames: a red dot that moves right and turns green."""
    await client.call(
        "create_sprite", path=str(path), width=4, height=4, frames=2, palette=PALETTE, **create
    )
    for frame, x, color in ((1, 0, RED), (2, 3, GREEN)):
        await client.call(
            "draw",
            path=str(path),
            frame=frame,
            ops=[{"op": "pixels", "points": [[x, 0]], "color": color}],
        )


async def size_of(client: Client, **args: Any) -> tuple[int, int]:
    image = await client.call("preview", **args)
    return png_size(base64.b64decode(image.data))


@pytest.mark.parametrize("color_mode", ["rgb", "indexed"])
async def test_read_pixels_matches_what_was_drawn(
    client: Client, workspace: Path, color_mode: str
) -> None:
    path = workspace / "dots.aseprite"
    await make_dots(client, path, color_mode=color_mode)
    result = await client.call("read_pixels", path=str(path), frame=2)
    assert result == {"x": 0, "y": 0, "rows": ["...a", "....", "....", "...."], "key": {"a": GREEN}}


async def test_read_pixels_output_draws_back_unchanged(client: Client, workspace: Path) -> None:
    path = workspace / "dots.aseprite"
    await make_dots(client, path)
    before = await client.call("read_pixels", path=str(path), rect=[0, 0, 2, 2])
    await client.call("draw", path=str(path), ops=[{"op": "clear"}, {"op": "rows", **before}])
    assert await client.call("read_pixels", path=str(path), rect=[0, 0, 2, 2]) == before


async def test_read_pixels_of_a_hidden_layer(client: Client, workspace: Path) -> None:
    path = workspace / "dots.aseprite"
    await make_dots(client, path)
    await client.call("add_layer", path=str(path), name="guide")
    await client.call(
        "draw",
        path=str(path),
        layer="guide",
        ops=[{"op": "pixels", "points": [[1, 1]], "color": GREEN}],
    )
    await client.call(
        "modify_sprite",
        path=str(path),
        ops=[{"op": "set_layer", "layer": "guide", "visible": False}],
    )
    flat = await client.call("read_pixels", path=str(path))
    assert flat["rows"][1] == "...."
    alone = await client.call("read_pixels", path=str(path), layer="guide")
    assert alone["rows"][:2] == ["....", ".a.."]


async def test_read_pixels_errors(client: Client, workspace: Path) -> None:
    path = workspace / "dots.aseprite"
    await make_dots(client, path)
    assert "frames 1-2" in await client.error("read_pixels", path=str(path), frame=3)
    assert "outside" in await client.error("read_pixels", path=str(path), rect=[0, 0, 5, 5])
    assert "not found" in await client.error("read_pixels", path=str(path), layer="nope")


async def test_preview_options(client: Client, workspace: Path) -> None:
    path = workspace / "dots.aseprite"
    await make_dots(client, path)
    one = {"path": str(path), "frame": 1, "scale": 4}
    assert await size_of(client, **one) == (16, 16)
    assert await size_of(client, **one, tiled=True) == (48, 48)
    assert await size_of(client, **one, rect=[0, 0, 2, 1]) == (8, 4)
    width, height = await size_of(client, **one, grid=True)
    assert width > 16 and height > 16
    assert await size_of(client, **one, onion=True, background="#102030") == (16, 16)


async def test_preview_follows_a_tags_playback_order(client: Client, workspace: Path) -> None:
    path = workspace / "walk.aseprite"
    await client.call("create_sprite", path=str(path), width=32, height=32, frames=4)
    await client.call(
        "tag_animation",
        path=str(path),
        name="walk",
        from_frame=1,
        to_frame=3,
        direction="pingpong",
    )
    # Playback is 1, 2, 3, 2: as wide as all four frames in a row.
    args = {"path": str(path), "scale": 4, "onion": True}
    assert await size_of(client, **args, tag="walk") == await size_of(client, **args)
    assert "walk" in await client.error("preview", path=str(path), tag="run")
    assert "not part of" in await client.error("preview", path=str(path), tag="walk", frame=4)


async def test_preview_does_not_change_the_file(client: Client, workspace: Path) -> None:
    path = workspace / "dots.aseprite"
    await make_dots(client, path)
    before = path.read_bytes()
    await client.call("preview", path=str(path), onion=True, grid=True)
    await client.call("read_pixels", path=str(path))
    assert path.read_bytes() == before


async def test_measure_frames_follows_the_dot(client: Client, workspace: Path) -> None:
    path = workspace / "dots.aseprite"
    await make_dots(client, path)
    result = await client.call("measure_frames", path=str(path))
    assert result == {
        "row": 0,
        "frames": [
            {"frame": 1, "bbox": [0, 0, 1, 1], "on_row": [[0, 0]]},
            {"frame": 2, "bbox": [3, 0, 1, 1], "on_row": [[3, 3]]},
        ],
    }
    assert "not found" in await client.error("measure_frames", path=str(path), tag="run")


async def test_export_gif_plays_a_tag_and_is_marked(client: Client, workspace: Path) -> None:
    path = workspace / "dots.aseprite"
    await make_dots(client, path)
    await client.call("add_frames", path=str(path), count=1, copy_from=1)
    await client.call(
        "tag_animation",
        path=str(path),
        name="bounce",
        from_frame=1,
        to_frame=3,
        direction="pingpong",
    )
    out = workspace / "bounce.gif"
    result = await client.call(
        "export_gif", path=str(path), out_gif=str(out), tag="bounce", scale=2
    )
    assert result == {"gif": str(out), "placeholder": True}
    data = out.read_bytes()
    assert data[:6] == b"GIF89a"
    assert struct.unpack("<HH", data[6:10]) == (8, 8)
    # One graphic control block per frame shown: ping-pong plays 1, 2, 3, 2.
    assert data.count(b"!\xf9\x04") == 4
    report = await client.call("placeholder_report", paths=[str(out)])
    assert report["placeholders"][0]["kind"] == "animated GIF"
    assert "not found" in await client.error(
        "export_gif", path=str(path), out_gif=str(out), tag="run"
    )
    out.write_bytes(b"GIF89a final art")
    assert "final art" in await client.error("export_gif", path=str(path), out_gif=str(out))


async def test_create_sprite_without_a_palette_reports_the_saved_one(
    client: Client, workspace: Path
) -> None:
    path = workspace / "plain.aseprite"
    info = await client.call("create_sprite", path=str(path), width=4, height=4)
    assert len(info["palette"]) < 256
    assert info == await client.call("sprite_info", path=str(path))


@pytest.mark.parametrize("topic", ["pixel_art", "color", "animation", "tiles_ui", "game_pieces"])
async def test_art_guide_serves_every_topic(client: Client, topic: str) -> None:
    result = await client.session.call_tool("art_guide", {"topic": topic})
    assert not result.is_error
    assert result.content[0].text.startswith("# ")


@pytest.mark.parametrize(
    ("tool", "arguments", "message"),
    [
        ("preview", {"layout": "horizontal"}, "no argument 'layout'. Accepted: path, frame"),
        ("measure_frames", {"frame": 1}, "no argument 'frame'"),
        ("read_pixels", {"x": 0, "w": 4}, "no argument 'x', 'w'"),
        ("draw", {"ops": [{"op": "rect", "width": 2}]}, "no key 'width'"),
        ("modify_sprite", {"ops": [{"op": "delete_tag", "tag": "a"}]}, "no key 'tag'"),
    ],
)
async def test_unknown_arguments_are_rejected_without_touching_the_file(
    client: Client, workspace: Path, tool: str, arguments: dict, message: str
) -> None:
    path = workspace / "dots.aseprite"
    await make_dots(client, path)
    before = path.read_bytes()
    assert message in await client.error(tool, path=str(path), **arguments)
    assert path.read_bytes() == before
