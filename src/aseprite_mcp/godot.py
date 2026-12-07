"""Generation of Godot 4 text resources (.tres) from Aseprite export data."""

from __future__ import annotations

import colorsys
from pathlib import Path
from typing import Any

from aseprite_mcp import terrain

# Marks a resource as an AI-generated placeholder; game code can check it with
# `resource.get_meta("placeholder", false)`. Detected by placeholder.is_placeholder.
PLACEHOLDER_META = "metadata/placeholder = true\n"


def project_root(path: Path) -> Path:
    """Validate that `path` is a Godot project folder and return it."""
    if not (path / "project.godot").is_file():
        raise ValueError(f"{path} is not a Godot project (no project.godot found)")
    return path


def res_path(project: Path, file: Path) -> str:
    """Convert a file inside `project` to a `res://` path."""
    try:
        return "res://" + file.resolve().relative_to(project.resolve()).as_posix()
    except ValueError:
        raise ValueError(f"{file} is not inside the Godot project {project}") from None


def _num(x: float) -> str:
    return f"{x:.6g}"


def _escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"')


def frame_order(start: int, end: int, direction: str) -> list[int]:
    """0-based frame indices for one playthrough of a tag, with direction baked in."""
    idx = list(range(start, end + 1))
    if direction == "reverse":
        return idx[::-1]
    if direction == "pingpong":
        return idx + idx[-2:0:-1]
    if direction == "pingpong_reverse":
        rev = idx[::-1]
        return rev + rev[-2:0:-1]
    return idx


def _slice_meta(slices: list[dict[str, Any]]) -> str:
    rects, pivots = [], []
    for item in slices:
        first = item["keys"][0]
        name = _escape(item["name"])
        b = first["bounds"]
        rects.append(f'"{name}": Rect2({b["x"]}, {b["y"]}, {b["w"]}, {b["h"]})')
        if pivot := first.get("pivot"):
            pivots.append(f'"{name}": Vector2({b["x"] + pivot["x"]}, {b["y"] + pivot["y"]})')
    text = ""
    for key, entries in (("slices", rects), ("pivots", pivots)):
        if entries:
            text += f"metadata/{key} = {{\n" + ",\n".join(entries) + "\n}\n"
    return text


def _keyed_slices(sheet: dict[str, Any]) -> dict[str, list[Any]]:
    """Per-frame boxes for slices keyed on several frames; a key lasts until the next."""
    boxes = {}
    for item in sheet["meta"].get("slices") or []:
        if len(item["keys"]) < 2:
            continue
        keys = sorted(item["keys"], key=lambda k: k["frame"])
        frames: list[Any] = []
        for i in range(len(sheet["frames"])):
            current = [k["bounds"] for k in keys if k["frame"] <= i]
            b = current[-1] if current else None
            frames.append([b["x"], b["y"], b["w"], b["h"]] if b else False)
        boxes[item["name"]] = frames
    return boxes


def _box_meta(boxes: dict[str, list[Any]], orders: dict[str, list[int]]) -> str:
    entries = []
    for name, frames in boxes.items():
        animations = []
        for animation, order in orders.items():
            rects = ", ".join(
                "Rect2({}, {}, {}, {})".format(*(frames[i] or (0, 0, 0, 0))) for i in order
            )
            animations.append(f'&"{_escape(animation)}": [{rects}]')
        entries.append(f'"{_escape(name)}": {{\n' + ",\n".join(animations) + "\n}")
    return "metadata/boxes = {\n" + ",\n".join(entries) + "\n}\n" if entries else ""


def spriteframes_tres(
    sheet: dict[str, Any],
    texture: str,
    *,
    placeholder: bool = False,
    boxes: dict[str, list[Any]] | None = None,
) -> tuple[str, list[str]]:
    """Build a SpriteFrames resource from Aseprite `--format json-array` sheet data.

    Every tag becomes an animation (or a single `default` animation if there are no tags).
    Godot plays an animation at `speed` FPS and scales each frame by its relative
    `duration`, so per-frame timing from Aseprite is preserved exactly. Tags with a repeat
    count are exported as non-looping. `placeholder` adds `metadata/placeholder = true`.

    Aseprite slices (hitboxes, attachment points) become `metadata/slices`, a dictionary
    of Rect2 in frame pixels from the top-left corner, and `metadata/pivots`. Only each
    slice's first key appears there.

    Boxes that change per frame become `metadata/boxes`:
    {name: {animation: [Rect2 per animation frame]}}, with an empty Rect2 for no box.
    They come from `boxes` ({name: [[x, y, w, h] or False per sprite frame]}, read from
    "box:<name>" layers) and from slices that have more than one key.

    Returns the resource text and the list of animation names.
    """
    frames = sheet["frames"]
    tags = sheet["meta"].get("frameTags") or [
        {"name": "default", "from": 0, "to": len(frames) - 1, "direction": "forward"}
    ]

    atlas = [
        f'[sub_resource type="AtlasTexture" id="f{i}"]\n'
        'atlas = ExtResource("1")\n'
        f"region = Rect2({f['frame']['x']}, {f['frame']['y']}, {f['frame']['w']}, "
        f"{f['frame']['h']})\n"
        for i, f in enumerate(frames)
    ]

    animations, names = [], []
    orders: dict[str, list[int]] = {}
    for tag in tags:
        order = frame_order(tag["from"], tag["to"], tag.get("direction", "forward"))
        base_ms = min(frames[i]["duration"] for i in order) or 100
        loops = tag.get("repeat") in (None, "", "0", 0)
        entries = ", ".join(
            "{\n"
            f'"duration": {_num(frames[i]["duration"] / base_ms)},\n'
            f'"texture": SubResource("f{i}")\n'
            "}"
            for i in order
        )
        animations.append(
            "{\n"
            f'"frames": [{entries}],\n'
            f'"loop": {"true" if loops else "false"},\n'
            f'"name": &"{_escape(tag["name"])}",\n'
            f'"speed": {_num(1000 / base_ms)}\n'
            "}"
        )
        names.append(tag["name"])
        orders[tag["name"]] = order

    text = (
        f'[gd_resource type="SpriteFrames" load_steps={len(frames) + 2} format=3]\n\n'
        f'[ext_resource type="Texture2D" path="{_escape(texture)}" id="1"]\n\n'
        + "\n".join(atlas)
        + "\n[resource]\nanimations = ["
        + ", ".join(animations)
        + "]\n"
        + _slice_meta(sheet["meta"].get("slices") or [])
        + _box_meta(_keyed_slices(sheet) | (boxes or {}), orders)
        + (PLACEHOLDER_META if placeholder else "")
    )
    return text, names


def _chosen_tiles(value: Any, tiles: list[tuple[int, int]], what: str) -> list[tuple[int, int]]:
    if value == "all":
        return list(tiles)
    chosen = [(int(x), int(y)) for x, y in value or []]
    if missing := [c for c in chosen if c not in tiles]:
        raise ValueError(f"{what}: tile(s) {missing} are empty or outside the tileset")
    return chosen


def tile_collision(
    collision: dict[str, Any], tile_size: tuple[int, int], tiles: list[tuple[int, int]]
) -> dict[tuple[int, int], tuple[list[tuple[float, float]], bool]]:
    """Turn a collision spec into {atlas coords: (polygon, one_way)}.

    The spec is {"solid": "all" | [[col,row],...], "one_way": [...], "shapes": [{"tile":
    [col,row], "points": [[x,y],...]}]} with points in pixels from the tile's top-left
    corner. Polygons are returned relative to the tile centre, as Godot stores them.
    """
    if unknown := set(collision) - {"solid", "one_way", "shapes"}:
        raise ValueError(f"unknown collision key(s): {', '.join(sorted(unknown))}")
    w, h = tile_size
    full = [(0, 0), (w, 0), (w, h), (0, h)]
    found: dict[tuple[int, int], tuple[list, bool]] = {}
    for cell in _chosen_tiles(collision.get("solid"), tiles, "collision.solid"):
        found[cell] = (full, False)
    for cell in _chosen_tiles(collision.get("one_way"), tiles, "collision.one_way"):
        found[cell] = (full, True)
    for shape in collision.get("shapes") or []:
        (cell,) = _chosen_tiles([shape["tile"]], tiles, "collision.shapes")
        if len(shape["points"]) < 3:
            raise ValueError("collision.shapes: a polygon needs at least 3 points")
        found[cell] = (shape["points"], found[cell][1] if cell in found else False)
    return {
        cell: ([(x - w / 2, y - h / 2) for x, y in points], one_way)
        for cell, (points, one_way) in found.items()
    }


def tile_terrains(
    terrains: list[dict[str, Any]], tiles: list[tuple[int, int]]
) -> tuple[int, list[str], dict[tuple[int, int], tuple[int, list[str]]]]:
    """Resolve terrain specs [{"name", "layout", "origin": [col,row]}] into the terrain set
    mode, terrain names and {atlas coords: (terrain index, peering bits)}."""
    layouts = {t.get("layout", "blob") for t in terrains}
    if len(layouts) != 1:
        raise ValueError("all terrains in one tileset must use the same layout")
    chosen = terrain.layout(layouts.pop())
    cells: dict[tuple[int, int], tuple[int, list[str]]] = {}
    for index, spec in enumerate(terrains):
        ox, oy = spec.get("origin", (0, 0))
        for column, row, joined in chosen.cells():
            cell = (ox + column, oy + row)
            if cell not in tiles:
                raise ValueError(
                    f"terrain '{spec['name']}' needs a painted tile at {list(cell)}; its layout "
                    f"is {chosen.columns}x{chosen.rows} tiles from origin {[ox, oy]}"
                )
            if cell in cells:
                raise ValueError(f"terrains overlap at tile {list(cell)}")
            cells[cell] = (index, [terrain.peering_bit(n) for n in sorted(joined)])
    return chosen.mode, [t["name"] for t in terrains], cells


def tileset_tres(
    texture: str,
    tile_size: tuple[int, int],
    extrude: int,
    tiles: list[tuple[int, int]],
    *,
    collision: dict[str, Any] | None = None,
    terrains: list[dict[str, Any]] | None = None,
    placeholder: bool = False,
) -> str:
    """Build a TileSet with one atlas source whose margins/separation match the extrusion.

    `collision` adds physics layer 0 (see tile_collision) and `terrains` adds terrain set 0
    for autotiling (see tile_terrains). `placeholder` adds `metadata/placeholder = true`.
    """
    tw, th = tile_size
    e = extrude
    shapes = tile_collision(collision, tile_size, tiles) if collision else {}
    mode, names, peers = tile_terrains(terrains, tiles) if terrains else (0, [], {})

    cells = []
    for x, y in tiles:
        prefix = f"{x}:{y}/0"
        cells.append(f"{prefix} = 0")
        if (x, y) in peers:
            index, bits = peers[x, y]
            cells.append(f"{prefix}/terrain_set = 0")
            cells.append(f"{prefix}/terrain = {index}")
            cells += [f"{prefix}/terrains_peering_bit/{bit} = {index}" for bit in bits]
        if (x, y) in shapes:
            points, one_way = shapes[x, y]
            flat = ", ".join(_num(v) for point in points for v in point)
            cells.append(f"{prefix}/physics_layer_0/polygon_0/points = PackedVector2Array({flat})")
            if one_way:
                cells.append(f"{prefix}/physics_layer_0/polygon_0/one_way = true")

    resource = [f"tile_size = Vector2i({tw}, {th})"]
    if shapes:
        resource.append("physics_layer_0/collision_layer = 1")
    if names:
        resource.append(f"terrain_set_0/mode = {mode}")
        for i, name in enumerate(names):
            r, g, b = colorsys.hsv_to_rgb((i * 0.37 + 0.3) % 1, 0.7, 0.8)
            color = f"Color({_num(r)}, {_num(g)}, {_num(b)}, 1)"
            resource.append(f'terrain_set_0/terrain_{i}/name = "{_escape(name)}"')
            resource.append(f"terrain_set_0/terrain_{i}/color = {color}")
    resource.append('sources/0 = SubResource("atlas")')

    return (
        '[gd_resource type="TileSet" load_steps=3 format=3]\n\n'
        f'[ext_resource type="Texture2D" path="{_escape(texture)}" id="1"]\n\n'
        '[sub_resource type="TileSetAtlasSource" id="atlas"]\n'
        'texture = ExtResource("1")\n'
        f"margins = Vector2i({e}, {e})\n"
        f"separation = Vector2i({2 * e}, {2 * e})\n"
        f"texture_region_size = Vector2i({tw}, {th})\n"
        + "\n".join(cells)
        + "\n\n[resource]\n"
        + "\n".join(resource)
        + "\n"
        + (PLACEHOLDER_META if placeholder else "")
    )


def stylebox_tres(
    texture: str,
    margins: tuple[int, ...],
    *,
    tile: bool = False,
    placeholder: bool = False,
) -> str:
    """Build a StyleBoxTexture (nine-slice). `margins` are left, top, right, bottom."""
    sides = zip(("left", "top", "right", "bottom"), margins, strict=True)
    lines = ['texture = ExtResource("1")']
    lines += [f"texture_margin_{side} = {_num(value)}" for side, value in sides]
    if tile:  # AXIS_STRETCH_MODE_TILE_FIT
        lines += ["axis_stretch_horizontal = 2", "axis_stretch_vertical = 2"]
    return (
        '[gd_resource type="StyleBoxTexture" load_steps=2 format=3]\n\n'
        f'[ext_resource type="Texture2D" path="{_escape(texture)}" id="1"]\n\n'
        "[resource]\n" + "\n".join(lines) + "\n" + (PLACEHOLDER_META if placeholder else "")
    )


def bmfont(
    png_name: str,
    sheet_size: tuple[int, int],
    cell: tuple[int, int],
    glyphs: list[tuple[str, int, int, int]],
    *,
    base: int,
    face: str,
) -> str:
    """Build a text BMFont (.fnt). `glyphs` are (character, x, y, advance) on the sheet."""
    cw, ch = cell
    lines = [
        f'info face="{face}" size={ch} bold=0 italic=0 charset="" unicode=1 stretchH=100 '
        "smooth=0 aa=1 padding=0,0,0,0 spacing=0,0",
        f"common lineHeight={ch} base={base} scaleW={sheet_size[0]} scaleH={sheet_size[1]} "
        "pages=1 packed=0",
        f'page id=0 file="{png_name}"',
        f"chars count={len(glyphs)}",
    ]
    lines += [
        f"char id={ord(c)} x={x} y={y} width={cw} height={ch} xoffset=0 yoffset=0 "
        f"xadvance={advance} page=0 chnl=15"
        for c, x, y, advance in glyphs
    ]
    return "\n".join(lines) + "\n"
