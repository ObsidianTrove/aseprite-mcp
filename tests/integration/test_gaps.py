"""Built-in font, placeholder audio and per-frame boxes, through the MCP server."""

from __future__ import annotations

import base64
from pathlib import Path

import pytest

from .support import ASEPRITE_AVAILABLE, Client

pytestmark = [
    pytest.mark.integration,
    pytest.mark.anyio,
    pytest.mark.skipif(
        not ASEPRITE_AVAILABLE, reason="Aseprite not found; set ASEPRITE_PATH to run"
    ),
]


async def make_attack(client: Client, path: Path) -> None:
    """Three frames; the hitbox is absent, then small, then large."""
    await client.call("create_sprite", path=str(path), width=16, height=16, frames=3)
    await client.call(
        "draw", path=str(path), frames=[1, 2, 3],
        ops=[{"op": "rect", "x": 4, "y": 4, "w": 8, "h": 12, "color": "#b13e53", "fill": True}],
    )  # fmt: skip
    await client.call("add_layer", path=str(path), name="box:hitbox")
    for frame, width in ((2, 2), (3, 4)):
        await client.call(
            "draw", path=str(path), layer="box:hitbox", frame=frame,
            ops=[{"op": "rect", "x": 12, "y": 6, "w": width, "h": 5, "color": "#00ff00",
                  "fill": True}],
        )  # fmt: skip
    await client.call(
        "tag_animation", path=str(path), name="attack", from_frame=1, to_frame=3,
        direction="reverse",
    )  # fmt: skip


async def test_box_layers_become_per_frame_boxes(
    client: Client, workspace: Path, godot_project: Path
) -> None:
    path = workspace / "attack.aseprite"
    await make_attack(client, path)
    info = await client.call("sprite_info", path=str(path))
    assert [(x["name"], x["visible"]) for x in info["layers"]][-1] == ("box:hitbox", False)
    await client.call("export_godot_spriteframes", path=str(path), godot_project=str(godot_project))
    tres = (godot_project / "assets" / "sprites" / "attack.tres").read_text(encoding="utf-8")
    assert '&"attack": [Rect2(12, 6, 4, 5), Rect2(12, 6, 2, 5), Rect2(0, 0, 0, 0)]' in tres


async def test_box_layers_never_appear_in_the_picture(client: Client, workspace: Path) -> None:
    """Even if someone leaves a box layer visible, and default drawing skips it."""
    path = workspace / "attack.aseprite"
    await make_attack(client, path)
    drawn = await client.call("draw", path=str(path), ops=[{"op": "clear"}], frame=1)
    assert drawn["layer"] == "Layer 1"
    project = workspace / "game"
    project.mkdir()
    (project / "project.godot").write_text("config_version=5\n", encoding="utf-8")
    args = {"path": str(path), "godot_project": str(project)}
    await client.call("export_godot_spriteframes", **args)
    hidden = (project / "assets" / "sprites" / "attack.png").read_bytes()
    await client.call(
        "modify_sprite", path=str(path),
        ops=[{"op": "set_layer", "layer": "box:hitbox", "visible": True}],
    )  # fmt: skip
    await client.call("export_godot_spriteframes", **args)
    assert (project / "assets" / "sprites" / "attack.png").read_bytes() == hidden


async def test_create_font_sheet_and_export(
    client: Client, workspace: Path, godot_project: Path
) -> None:
    path = workspace / "font.aseprite"
    sheet = await client.call("create_font_sheet", path=str(path), shadow="#1a1c2c")
    assert (sheet["glyph_w"], sheet["glyph_h"], len(sheet["characters"])) == (6, 9, 95)
    image = await client.call("preview", path=str(path), scale=1)
    assert base64.b64decode(image.data).startswith(b"\x89PNG")
    result = await client.call(
        "export_bitmap_font", path=str(path), godot_project=str(godot_project),
        characters=sheet["characters"], glyph_w=sheet["glyph_w"], glyph_h=sheet["glyph_h"],
        baseline=sheet["baseline"],
    )  # fmt: skip
    assert result["glyphs"] == 95
    fnt = (godot_project / "assets" / "fonts" / "font.fnt").read_text(encoding="utf-8")
    assert f"char id={ord('A')} " in fnt


async def test_create_sound_is_marked_and_protects_final_audio(
    client: Client, godot_project: Path
) -> None:
    path = godot_project / "assets" / "audio" / "jump.wav"
    result = await client.call("create_sound", out_wav=str(path), preset="jump")
    assert result["placeholder"] is True
    assert result["ms"] == 180
    report = await client.call("placeholder_report", paths=[str(godot_project)])
    assert [f["kind"] for f in report["placeholders"]] == ["sound"]

    path.write_bytes(b"RIFF final audio")
    message = await client.error("create_sound", out_wav=str(path), preset="jump")
    assert "final art" in message
    message = await client.error(
        "create_sound", out_wav=str(path.with_name("x.wav")), preset="boom"
    )
    assert "unknown preset" in message
