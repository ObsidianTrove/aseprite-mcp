"""Load the exported resources in a real Godot engine.

Set GODOT_PATH to a Godot 4 executable (on Windows, the `_console.exe` build) to run these.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from .support import ASEPRITE_AVAILABLE, Client
from .test_gaps import make_attack
from .test_tools import make_slime

GODOT = os.environ.get("GODOT_PATH") or shutil.which("godot")
PROBE = Path(__file__).with_name("godot_probe.gd")

pytestmark = [
    pytest.mark.integration,
    pytest.mark.anyio,
    pytest.mark.skipif(
        not (ASEPRITE_AVAILABLE and GODOT and Path(GODOT).is_file()),
        reason="needs Aseprite and Godot; set GODOT_PATH to run",
    ),
]


def run_godot(project: Path, *args: str) -> str:
    proc = subprocess.run(
        [str(GODOT), "--headless", "--path", str(project), *args],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=180,
    )
    output = proc.stdout + proc.stderr
    assert proc.returncode == 0, output
    errors = [line for line in output.splitlines() if "ERROR" in line]
    assert not errors, output
    return output


def probe(project: Path, *resources: str) -> dict[str, Any]:
    """Import the project's textures, then describe each resource as the engine loads it."""
    run_godot(project, "--import")
    output = run_godot(project, "--script", str(PROBE), "--", *resources)
    line = next(line for line in output.splitlines() if line.startswith("PROBE "))
    return json.loads(line.removeprefix("PROBE "))


async def test_spriteframes_load_in_godot(
    client: Client, workspace: Path, godot_project: Path
) -> None:
    path = workspace / "slime.aseprite"
    await make_slime(client, path)
    result = await client.call(
        "export_godot_spriteframes", path=str(path), godot_project=str(godot_project)
    )
    loaded = probe(godot_project, result["spriteframes"])[result["spriteframes"]]
    assert loaded["class"] == "SpriteFrames"
    assert loaded["placeholder"] is True
    assert loaded["animations"]["idle"] == {
        "durations": [1.0, 1.0],
        "fps": pytest.approx(1000 / 150),
        "loop": True,
        "size": [16, 16],
    }
    assert loaded["animations"]["hurt"]["loop"] is False


async def test_tileset_collision_and_autotiling_work_in_godot(
    client: Client, workspace: Path, godot_project: Path
) -> None:
    path = workspace / "ground.aseprite"
    made = await client.call(
        "create_terrain_tiles", path=str(path), tile_size=16, fill="#38b764", edge="#257179"
    )
    result = await client.call(
        "export_tileset", path=str(path), out_png=str(godot_project / "tiles" / "ground.png"),
        tile_w=16, tile_h=16, godot_project=str(godot_project), terrains=[made["terrain"]],
        collision={
            "solid": "all",
            "one_way": [[1, 0]],
            "shapes": [{"tile": [2, 0], "points": [[0, 16], [16, 0], [16, 16]]}],
        },
    )  # fmt: skip
    loaded = probe(godot_project, result["tileset"])[result["tileset"]]
    assert loaded["tiles"] == 47
    assert loaded["collision"]["0,0"] == {
        "points": [[-8, -8], [8, -8], [8, 8], [-8, 8]],
        "one_way": False,
    }
    assert loaded["collision"]["1,0"]["one_way"] is True
    assert loaded["collision"]["2,0"]["points"] == [[-8, 8], [8, -8], [8, 8]]
    assert loaded["terrain"] == "ground"
    # A 3x3 block missing its top-right cell: Godot must pick exactly matching tiles.
    assert loaded["autotile"] == {
        "0,0": ["bottom", "bottom_right", "right"],
        "1,1": ["bottom", "bottom_left", "bottom_right", "left", "right", "top", "top_left"],
        "2,2": ["left", "top", "top_left"],
    }


async def test_ui_font_and_hitboxes_load_in_godot(
    client: Client, workspace: Path, godot_project: Path
) -> None:
    panel = workspace / "panel.aseprite"
    await client.call("create_sprite", path=str(panel), width=16, height=16, background="#333c57")
    await client.call("modify_sprite", path=str(panel), ops=[
        {"op": "set_slice", "name": "panel", "x": 0, "y": 0, "w": 16, "h": 16,
         "center": [3, 4, 10, 9]},
    ])  # fmt: skip
    style = await client.call(
        "export_stylebox", path=str(panel), godot_project=str(godot_project)
    )  # fmt: skip

    digits = workspace / "digits.aseprite"
    await client.call("create_sprite", path=str(digits), width=24, height=8)
    await client.call("draw", path=str(digits), ops=[
        {"op": "rect", "x": 0, "y": 0, "w": 2, "h": 8, "color": "#ffffff", "fill": True},
        {"op": "rect", "x": 8, "y": 0, "w": 5, "h": 8, "color": "#ffffff", "fill": True},
    ])  # fmt: skip
    font = await client.call(
        "export_bitmap_font", path=str(digits), godot_project=str(godot_project),
        characters="18 ", glyph_w=8, glyph_h=8,
    )  # fmt: skip

    hero = workspace / "hero.aseprite"
    await client.call("create_sprite", path=str(hero), width=16, height=16, background="#b13e53")
    await client.call("modify_sprite", path=str(hero), ops=[
        {"op": "set_slice", "name": "hitbox", "x": 3, "y": 4, "w": 10, "h": 12},
    ])  # fmt: skip
    frames = await client.call(
        "export_godot_spriteframes", path=str(hero), godot_project=str(godot_project)
    )

    loaded = probe(godot_project, style["stylebox"], font["font"], frames["spriteframes"])
    assert loaded[style["stylebox"]]["margins"] == [3, 4, 3, 3]
    assert loaded[style["stylebox"]]["placeholder"] is True
    assert loaded[font["font"]]["widths"] == {"1": 3, "8": 6, " ": 4}
    assert loaded[frames["spriteframes"]]["slices"] == {"hitbox": [3, 4, 10, 12]}


async def test_audio_alphabet_and_boxes_load_in_godot(
    client: Client, workspace: Path, godot_project: Path
) -> None:
    sound = godot_project / "audio" / "coin.wav"
    music = godot_project / "audio" / "music.wav"
    await client.call("create_sound", out_wav=str(sound), preset="coin")
    await client.call(
        "create_sound", out_wav=str(music), loop=True,
        tones=[{"note": "C4", "ms": 250}, {"note": "G4", "ms": 250}],
    )  # fmt: skip
    path = workspace / "font.aseprite"
    sheet = await client.call("create_font_sheet", path=str(path))
    font = await client.call(
        "export_bitmap_font", path=str(path), godot_project=str(godot_project),
        characters=sheet["characters"], glyph_w=sheet["glyph_w"], glyph_h=sheet["glyph_h"],
        baseline=sheet["baseline"],
    )  # fmt: skip
    attack = workspace / "attack.aseprite"
    await make_attack(client, attack)
    frames = await client.call(
        "export_godot_spriteframes", path=str(attack), godot_project=str(godot_project)
    )

    loaded = probe(
        godot_project, "res://audio/coin.wav", "res://audio/music.wav", font["font"],
        frames["spriteframes"],
    )  # fmt: skip
    assert loaded["res://audio/coin.wav"]["length"] == pytest.approx(0.29, abs=0.01)
    assert loaded["res://audio/coin.wav"]["loops"] is False
    assert loaded["res://audio/music.wav"]["loops"] is True
    assert loaded[font["font"]]["widths"] == {"1": 4, "8": 6, " ": 2}
    assert loaded[frames["spriteframes"]]["box_widths"] == {"hitbox/attack": [4, 2, 0]}
