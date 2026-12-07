"""Drawing ops, structural edits and recorded re-exports."""

from __future__ import annotations

import json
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

RED, GREEN = "#ff0000", "#00ff00"


async def grid(client: Client, path: Path, frame: int = 1) -> list[str]:
    """The frame as text: 'r' red, 'g' green, '.' transparent."""
    result = await client.call(
        "run_lua",
        code="""
            local s = app.open(params.path)
            local img = Image(s.width, s.height, ColorMode.RGB)
            img:clear()
            img:drawSprite(s, params.frame)
            local rows = {}
            for y = 0, s.height - 1 do
              local row = ""
              for x = 0, s.width - 1 do
                -- not Color(v), which reads v as an index when the sprite is indexed
                local v, pc = img:getPixel(x, y), app.pixelColor
                row = row .. (pc.rgbaA(v) == 0 and "."
                  or (pc.rgbaR(v) > pc.rgbaG(v) and "r" or "g"))
              end
              rows[#rows + 1] = row
            end
            return rows
        """,
        params={"path": str(path), "frame": frame},
    )
    return result["result"]


async def sprite(client: Client, path: Path, rows: list[str], **args: object) -> None:
    await client.call("create_sprite", path=str(path), width=len(rows[0]), height=len(rows), **args)
    await client.call("draw", path=str(path), ops=[
        {"op": "rows", "rows": rows, "key": {"r": RED, "g": GREEN}},
    ])  # fmt: skip


@pytest.mark.parametrize(
    ("op", "expected"),
    [
        ({"op": "flip", "axis": "horizontal"}, [".gr", "...", "..."]),
        ({"op": "flip", "axis": "vertical"}, ["...", "...", "rg."]),
        ({"op": "rotate", "angle": 90}, ["..r", "..g", "..."]),
        ({"op": "rotate", "angle": 270}, ["...", "g..", "r.."]),
        ({"op": "shift", "dx": 2, "dy": 1}, ["...", "..r", "..."]),
        ({"op": "shift", "dx": 2, "dy": 0, "wrap": True}, ["g.r", "...", "..."]),
        ({"op": "fill", "x": 2, "y": 2, "color": GREEN}, ["rgg", "ggg", "ggg"]),
        ({"op": "outline", "color": GREEN}, ["rgg", "gg.", "..."]),
        ({"op": "paste", "x": 0, "y": 2, "rect": [0, 0, 2, 1], "flip_x": True},
         ["rg.", "...", "gr."]),
    ],
)  # fmt: skip
async def test_draw_transforms(
    lua_client: Client, workspace: Path, op: dict, expected: list[str]
) -> None:
    path = workspace / "t.aseprite"
    await sprite(lua_client, path, ["rg.", "...", "..."])
    await lua_client.call("draw", path=str(path), ops=[op])
    assert await grid(lua_client, path) == expected


async def test_draw_shapes(lua_client: Client, workspace: Path) -> None:
    path = workspace / "shapes.aseprite"
    await lua_client.call("create_sprite", path=str(path), width=5, height=5)
    await lua_client.call("draw", path=str(path), ops=[
        {"op": "polygon", "points": [[0, 4], [2, 0], [4, 4]], "color": RED, "fill": True},
    ])  # fmt: skip
    assert await grid(lua_client, path) == ["..r..", "..rr.", ".rrr.", ".rrrr", "rrrrr"]
    await lua_client.call("draw", path=str(path), ops=[
        {"op": "clear"},
        {"op": "ellipse", "x": 0, "y": 0, "w": 5, "h": 5, "color": RED},
    ])  # fmt: skip
    rows = await grid(lua_client, path)
    assert rows[2] == "r...r"
    assert rows == rows[::-1]


@pytest.mark.parametrize("mode", ["rgb", "indexed"])
async def test_paste_from_another_sprite(lua_client: Client, workspace: Path, mode: str) -> None:
    source, target = workspace / "source.aseprite", workspace / "target.aseprite"
    await sprite(lua_client, source, ["r.", ".g"])
    await lua_client.call(
        "create_sprite", path=str(target), width=3, height=3, color_mode=mode,
        palette=["#000000", RED, GREEN],
    )  # fmt: skip
    await lua_client.call(
        "draw", path=str(target), ops=[{"op": "paste", "x": 1, "y": 1, "src": str(source)}]
    )
    assert await grid(lua_client, target) == ["...", ".r.", "..g"]


async def test_paste_source_must_be_inside_roots(client: Client, workspace: Path) -> None:
    path = workspace / "x.aseprite"
    await client.call("create_sprite", path=str(path), width=4, height=4)
    message = await client.error(
        "draw", path=str(path),
        ops=[{"op": "paste", "src": str(workspace.parent / "other.aseprite")}],
    )  # fmt: skip
    assert "outside the allowed folders" in message


async def test_modify_sprite_frames_layers_and_tags(lua_client: Client, workspace: Path) -> None:
    path = workspace / "m.aseprite"
    await sprite(lua_client, path, ["r."])
    await lua_client.call("add_frames", path=str(path), count=2)
    await lua_client.call(
        "draw", path=str(path), frame=3, ops=[{"op": "pixels", "points": [[1, 0, GREEN]]}]
    )
    await lua_client.call("tag_animation", path=str(path), name="a", from_frame=1, to_frame=2)

    await lua_client.call("modify_sprite", path=str(path), ops=[
        {"op": "move_frame", "frame": 3, "to": 1},
    ])  # fmt: skip
    assert [await grid(lua_client, path, f) for f in (1, 2, 3)] == [[".g"], ["r."], [".."]]

    info = await lua_client.call("modify_sprite", path=str(path), ops=[
        {"op": "delete_frames", "frames": [3]},
        {"op": "rename_layer", "layer": "Layer 1", "name": "Body"},
        {"op": "delete_tag", "name": "a"},
        {"op": "resize_canvas", "width": 3, "height": 2, "offset_x": 1, "offset_y": 1},
    ])  # fmt: skip
    assert len(info["frames"]) == 2
    assert [layer["name"] for layer in info["layers"]] == ["Body"]
    assert not info["tags"]
    assert await grid(lua_client, path, 2) == ["...", ".r."]


async def test_batch_export_repeats_each_recorded_export(
    lua_client: Client, godot_project: Path
) -> None:
    placeholders = godot_project / "art" / "placeholder"
    finals = godot_project / "art" / "final"
    tiles = placeholders / "tiles" / "ground.aseprite"
    icon = placeholders / "ui" / "icon.aseprite"
    await lua_client.call(
        "create_sprite", path=str(tiles), width=32, height=16, background="#38b764"
    )
    await lua_client.call("create_sprite", path=str(icon), width=8, height=8, background=RED)
    out = godot_project / "assets" / "world" / "ground.png"
    await lua_client.call(
        "export_tileset", path=str(tiles), out_png=str(out), tile_w=16, tile_h=16,
        godot_project=str(godot_project), collision={"solid": "all"},
    )  # fmt: skip
    await lua_client.call(
        "export_spritesheet", path=str(icon),
        out_png=str(godot_project / "assets" / "ui" / "icon.png"), padding=0,
    )  # fmt: skip
    manifest = json.loads((godot_project / "art" / "exports.json").read_text(encoding="utf-8"))
    assert sorted(manifest) == ["tiles/ground", "ui/icon"]

    # Final art at the mirrored paths is exported the same way, to the same places.
    for source in (tiles, icon):
        final = finals / source.relative_to(placeholders)
        final.parent.mkdir(parents=True, exist_ok=True)
        await lua_client.call(
            "run_lua",
            code="""
                local s = Sprite { fromFile = params.src }
                s.properties.aseprite_mcp_placeholder = false
                s.data = ""
                s:saveAs(params.out)
            """,
            params={"src": str(source), "out": str(final)},
        )
        # Drop the marker key entirely, as a hand-made file would not have it.
        final.write_bytes(
            final.read_bytes().replace(b"aseprite_mcp_placeholder", b"aseprite_mcp_handmade___")
        )
    result = await lua_client.call(
        "batch_export", src_dir=str(finals), godot_project=str(godot_project)
    )
    assert result["failed"] == {}
    assert result["exported"] == [
        "res://assets/world/ground.tres",
        "res://assets/ui/icon.png",
    ]
    assert result["placeholders"] == []
    tres = out.with_suffix(".tres").read_text(encoding="utf-8")
    assert 'type="TileSet"' in tres
    assert "physics_layer_0" in tres
    assert not (godot_project / "assets" / "sprites").exists()
    report = await lua_client.call("placeholder_report", paths=[str(godot_project / "assets")])
    assert report["count"] == 0


async def test_bad_collision_keeps_previous_export(client: Client, godot_project: Path) -> None:
    path = godot_project / "art" / "placeholder" / "t.aseprite"
    await client.call("create_sprite", path=str(path), width=16, height=16, background=RED)
    out = godot_project / "t.png"
    args = {
        "path": str(path), "out_png": str(out), "tile_w": 16, "tile_h": 16,
        "godot_project": str(godot_project),
    }  # fmt: skip
    await client.call("export_tileset", **args)
    before = out.read_bytes(), out.with_suffix(".tres").read_bytes()
    message = await client.error("export_tileset", **args, collision={"solid": [[5, 5]]})
    assert "empty or outside the tileset" in message
    assert (out.read_bytes(), out.with_suffix(".tres").read_bytes()) == before
