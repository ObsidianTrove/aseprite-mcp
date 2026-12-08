"""MCP server exposing Aseprite as tools for creating and exporting placeholder game assets.

Every tool call runs a separate headless Aseprite process (`aseprite -b`), so the server
never interferes with an editor window the user has open.

Everything the server writes is marked as an AI-generated placeholder, and final
(unmarked) art is never modified or overwritten; see placeholder.py.

Configuration (environment variables):
    ASEPRITE_PATH           Aseprite executable (auto-detected when unset)
    ASEPRITE_MCP_ROOTS      Folders the server may read/write, separated by os.pathsep
                            (';' on Windows, ':' elsewhere). Defaults to the home folder.
    ASEPRITE_MCP_ALLOW_LUA  Set to 1 to enable the run_lua tool
    ASEPRITE_TIMEOUT        Seconds before an Aseprite invocation is aborted (default 120)
"""

from __future__ import annotations

import functools
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal, TypeVar

from mcp.server.mcpserver import Image, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import ToolAnnotations

from aseprite_mcp import arguments as args
from aseprite_mcp import audio, font, godot, placeholder, recipes, render, terrain
from aseprite_mcp.aseprite import Aseprite
from aseprite_mcp.config import Settings
from aseprite_mcp.paths import resolve, resolve_output

settings = Settings.from_env()
aseprite = Aseprite(settings.aseprite, settings.timeout)


class StrictServer(MCPServer):
    """An MCPServer that refuses unknown arguments; the SDK would drop them silently."""

    async def call_tool(self, name: str, arguments: dict[str, Any], context: Any = None) -> Any:
        found = next((t for t in await self.list_tools() if t.name == name), None)
        if found is not None:
            try:
                accepted = tuple(found.input_schema.get("properties", {}))
                args.check_names(arguments, accepted, name, "argument")
                args.check_call(name, arguments)
            except ValueError as e:
                raise ToolError(f"Error executing tool {name}: {e}") from e
        return await super().call_tool(name, arguments, context)


mcp = StrictServer(
    "aseprite",
    instructions=(
        "Tools for building placeholder pixel-art game assets with Aseprite and exporting them "
        "to Godot 4. Every file these tools write is marked as an AI-generated placeholder, to "
        "be replaced by final art before release; final (unmarked) art is never modified or "
        "overwritten. Keep placeholder sources under art/placeholder/ in the game project, at "
        "the same relative path the final source will use under art/final/, and export with "
        "stable names so final art can later replace each file in place. "
        "Frames are 1-based. Colors are '#rrggbb' or '#rrggbbaa'. All paths must be absolute "
        f"and inside: {', '.join(map(str, settings.roots))}. "
        "Before making art, read art_guide for that kind of asset. Build in stages and "
        "preview each one; for animation, check the motion before adding detail. "
        "Typical flow: create_sprite -> draw (the 'rows' op suits pixel art) -> add_frames / "
        "tag_animation -> preview to check the result (silhouette, grid, onion, tag and tiled "
        "help find faults; measure_frames checks positions across frames; read_pixels gives "
        "exact pixels to correct; export_gif lets the user watch it) -> "
        "export_godot_spriteframes, "
        "export_tileset (create_terrain_tiles makes autotile sheets), export_stylebox "
        "(UI panels), export_bitmap_font (create_font_sheet makes a ready alphabet) or "
        "export_spritesheet (icons, backgrounds). create_sound makes placeholder audio. "
        "placeholder_report lists what still needs final art."
    ),
)

Direction = Literal["forward", "reverse", "pingpong", "pingpong_reverse"]
Dithering = Literal["none", "ordered", "old"]
GuideTopic = Literal["pixel_art", "color", "animation", "tiles_ui", "game_pieces"]
GUIDES = Path(__file__).resolve().parent / "guides"
F = TypeVar("F", bound=Callable[..., Any])


def tool(*, read_only: bool = False, idempotent: bool = False) -> Callable[[F], F]:
    """Register an MCP tool.

    Exceptions are re-raised as ToolError so their message reaches the model, which lets
    it correct the call; otherwise the SDK reports only a generic failure. The annotations
    tell clients which tools are safe to run without asking the user.
    """

    def register(fn: F) -> F:
        @functools.wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            try:
                return fn(*args, **kwargs)
            except ToolError:
                raise
            except Exception as e:
                raise ToolError(f"{type(e).__name__}: {e}") from e

        annotations = ToolAnnotations(
            read_only_hint=read_only,
            destructive_hint=None if read_only else True,
            idempotent_hint=read_only or idempotent,
            open_world_hint=False,
        )
        mcp.tool(annotations=annotations)(wrapper)
        return fn

    return register


def _in(raw: str) -> str:
    """A file the tool only reads."""
    return str(resolve(raw, settings.roots, must_exist=True))


def _edit(raw: str) -> str:
    """An existing sprite the tool modifies in place; it must be a placeholder."""
    return str(placeholder.require_placeholder(resolve(raw, settings.roots, must_exist=True)))


def _new(raw: str) -> str:
    """A sprite the tool creates; it may only replace an existing placeholder."""
    return str(placeholder.require_placeholder(resolve_output(raw, settings.roots)))


def _out(raw: str) -> str:
    """An export target; see placeholder.guard_export."""
    return str(resolve_output(raw, settings.roots))


def _godot_project(raw: str) -> Path:
    return godot.project_root(resolve(raw, settings.roots, must_exist=True))


# --------------------------------------------------------------------------- authoring


@tool()
def create_sprite(
    path: str,
    width: int,
    height: int,
    frames: int = 1,
    color_mode: Literal["rgb", "indexed", "gray"] = "rgb",
    palette: list[str] | None = None,
    background: str | None = None,
    duration_ms: int = 100,
    layer_name: str = "Layer 1",
) -> dict:
    """Create a new .aseprite file, marked as an AI-generated placeholder.

    `palette` is a list of '#rrggbb' colors; using one fixed palette keeps an asset set
    consistent. `background` fills the first layer; omit it for a transparent sprite.
    """
    return aseprite.lua(
        "create_sprite", path=_new(path), width=width, height=height, frames=frames,
        color_mode=color_mode, palette=palette, background=background,
        duration_ms=duration_ms, layer_name=layer_name,
    )  # fmt: skip


@tool(read_only=True)
def sprite_info(path: str) -> dict:
    """Describe a sprite: size, color mode, whether it is a placeholder, frames (1-based,
    with durations), layers (bottom to top), animation tags and palette."""
    return aseprite.lua("sprite_info", path=_in(path))


@tool()
def add_layer(path: str, name: str, group: bool = False, parent: str | None = None) -> dict:
    """Add a layer (or a layer group when group=True) on top. `parent` places it inside an
    existing group."""
    return aseprite.lua("add_layer", path=_edit(path), name=name, group=group, parent=parent)


@tool()
def add_frames(
    path: str,
    count: int = 0,
    copy_from: int | None = None,
    duration_ms: int | None = None,
    duration_from: int | None = None,
    duration_to: int | None = None,
) -> dict:
    """Append `count` frames, either empty or copied from frame `copy_from`.

    Copying a frame and then editing the copy is the simplest way to animate. Optionally
    sets `duration_ms` on frames duration_from..duration_to (default: all frames); use
    count=0 to change durations only. Existing animation tags are left unchanged.
    """
    return aseprite.lua(
        "add_frames", path=_edit(path), count=count, copy_from=copy_from,
        duration_ms=duration_ms, duration_from=duration_from, duration_to=duration_to,
    )  # fmt: skip


@tool()
def tag_animation(
    path: str,
    name: str,
    from_frame: int,
    to_frame: int,
    direction: Direction = "forward",
    repeat: int = 0,
) -> dict:
    """Tag a frame range as a named animation such as 'idle', 'walk' or 'attack'.

    Tag names become animation names in Godot. repeat=0 loops forever; a positive value
    makes the animation play through and stop. A tag with the same name is replaced.
    """
    return aseprite.lua(
        "tag_animation", path=_edit(path), name=name, from_frame=from_frame,
        to_frame=to_frame, direction=direction, repeat=repeat,
    )  # fmt: skip


@tool()
def draw(
    path: str,
    ops: list[dict[str, Any]],
    layer: str | None = None,
    frame: int = 1,
    frames: list[int] | None = None,
) -> dict:
    """Draw on a layer (default: the topmost image layer) at `frame`, or on every frame
    listed in `frames`. Ops are applied in order; colors are '#rrggbb' or '#rrggbbaa'.

      {"op":"rows","x":0,"y":0,"rows":["..kk..",".kssk."],"key":{"k":"#1a1c2c","s":"#f4b41b"}}
          Pixel-art grid: one character per pixel, '.' or ' ' leaves the pixel unchanged.
          Best suited to sprites.
      {"op":"pixels","points":[[x,y],...],"color":"#ffffff"}  or points [[x,y,"#rrggbb"],...]
      {"op":"rect","x":0,"y":0,"w":8,"h":8,"color":"#000000","fill":true}
      {"op":"line","x1":0,"y1":0,"x2":7,"y2":7,"color":"#000000"}
      {"op":"circle","cx":8,"cy":8,"r":4,"color":"#000000","fill":false}
      {"op":"clear"}  or  {"op":"clear","color":"#00000000"}
      {"op":"fill","x":4,"y":4,"color":"#38b764"}        flood fill the connected area
      {"op":"ellipse","x":0,"y":0,"w":10,"h":6,"color":"#000000","fill":true}
      {"op":"polygon","points":[[0,7],[4,0],[8,7]],"color":"#000000","fill":true}
      {"op":"outline","color":"#1a1c2c"}                 border around the drawn pixels
      {"op":"flip","axis":"horizontal"}                  or "vertical"
      {"op":"shift","dx":0,"dy":1,"wrap":false}          move pixels
      {"op":"rotate","angle":90}                         90, 180 or 270, clockwise
      {"op":"paste","x":0,"y":0,"src_frame":1,"rect":[0,0,16,16],"flip_x":true}
          Copy pixels, skipping transparent ones, from this sprite or from "src" (another
          file), optionally only "src_layer". Defaults to the whole of the same frame.

    flip, shift and rotate act on the whole canvas, or on a region given as x, y, w, h.
    """
    args.check_ops(ops, args.DRAW_OPS)
    for op in ops:
        if op.get("op") == "paste" and op.get("src"):
            op["src"] = _in(op["src"])
    return aseprite.lua("draw", path=_edit(path), ops=ops, layer=layer, frame=frame, frames=frames)


@tool()
def modify_sprite(path: str, ops: list[dict[str, Any]]) -> dict:
    """Change a sprite's structure. Ops are applied in order.

    {"op":"delete_frames","frames":[3,4]}
    {"op":"move_frame","frame":4,"to":2}       reorder; tag ranges keep their positions
    {"op":"delete_layer","layer":"Shadow"}
    {"op":"rename_layer","layer":"Layer 1","name":"Body"}
    {"op":"set_layer","layer":"Guide","visible":false,"opacity":128}
    {"op":"delete_tag","name":"walk"}
    {"op":"set_slice","name":"hitbox","x":3,"y":4,"w":10,"h":12}
        A named rectangle (hitbox, hurtbox, muzzle point), optionally with "pivot":[x,y]
        and, for UI panels, "center":[x,y,w,h]; both are relative to the slice. Replaces
        a slice of the same name. Slices are exported with SpriteFrames.
        For a box that changes per frame, instead add_layer "box:hitbox" (kept hidden)
        and draw a filled rect on it in each frame that has one.
    {"op":"delete_slice","name":"hitbox"}
    {"op":"resize_canvas","width":24,"height":24,"offset_x":4,"offset_y":8}
        The offset is where the old top-left corner lands.
    """
    args.check_ops(ops, args.MODIFY_OPS)
    return aseprite.lua("modify_sprite", path=_edit(path), ops=ops)


@tool()
def create_terrain_tiles(
    path: str,
    tile_size: int,
    fill: str,
    edge: str,
    layout: Literal["blob", "sides"] = "blob",
    border: int = 2,
) -> dict:
    """Create a placeholder autotile sheet: `fill` tiles with an `edge` border wherever
    they do not connect. 'blob' makes 47 tiles (8x6) for ground and walls; 'sides' makes
    16 tiles (4x4) for paths and pipes.

    Pass the returned `terrain` to export_tileset's `terrains` so Godot can autotile it.
    Details may be painted over with draw, keeping the tile positions.
    """
    chosen = terrain.layout(layout)
    target = _new(path)
    ops = terrain.draw_ops(layout, tile_size, fill, edge, border)
    aseprite.lua(
        "create_sprite", path=target, width=chosen.columns * tile_size,
        height=chosen.rows * tile_size,
    )  # fmt: skip
    aseprite.lua("draw", path=target, ops=ops)
    return {
        "path": target,
        "tile_w": tile_size,
        "tile_h": tile_size,
        "tiles": len(chosen.tiles),
        "terrain": {"name": Path(target).stem, "layout": layout, "origin": [0, 0]},
    }


@tool()
def create_font_sheet(path: str, color: str = "#f4f4f4", shadow: str | None = None) -> dict:
    """Create a placeholder font sheet with a built-in pixel font (all printable ASCII),
    optionally with a drop shadow. Pass the returned `characters`, `glyph_w`, `glyph_h`
    and `baseline` to export_bitmap_font."""
    target = _new(path)
    glyph_w, glyph_h, width, height = font.sheet_size(shadow is not None)
    aseprite.lua("create_sprite", path=target, width=width, height=height)
    aseprite.lua("draw", path=target, ops=font.sheet_ops(color, shadow))
    return {
        "path": target,
        "characters": font.CHARACTERS,
        "glyph_w": glyph_w,
        "glyph_h": glyph_h,
        "baseline": font.BASELINE,
    }


@tool()
def create_sound(
    out_wav: str,
    preset: str | None = None,
    tones: list[dict[str, Any]] | None = None,
    loop: bool = False,
    volume: float = 0.5,
    seed: int = 0,
) -> dict:
    """Create a placeholder sound effect or music loop as a WAV file, normally under the
    game's assets/audio/. Final audio replaces the file under the same name.

    `preset` is coin, jump, hit, hurt, explosion, laser, powerup, select, step, win or
    lose. Or give `tones`, played in order:
      {"note":"C4","ms":200,"wave":"square","to":"C5","volume":0.8}
    `note` is a name, a frequency in Hz or "rest"; wave is square, triangle, saw, sine or
    noise; `to` slides the pitch. loop=True marks it to loop in Godot, for music.
    """
    args.check_items(tones, args.TONE, "tones")
    path = Path(_out(out_wav))
    if path.suffix.lower() != ".wav":
        raise ValueError("out_wav must end in .wav")
    placeholder.require_placeholder(path)
    if (preset is None) == (tones is None):
        raise ValueError("give either preset or tones")
    if preset is not None and preset not in audio.PRESETS:
        raise ValueError(f"unknown preset '{preset}' (use {', '.join(audio.PRESETS)})")
    samples = audio.synthesize(tones or audio.PRESETS[preset], volume=volume, seed=seed)
    comment = f"{placeholder.MARKER}: {placeholder.NOTICE}"
    path.write_bytes(audio.wav_bytes(samples, comment=comment, loop=loop))
    return {"wav": str(path), **audio.info(path.read_bytes()), "loop": loop, "placeholder": True}


@tool()
def set_palette(
    path: str,
    colors: list[str] | None = None,
    palette_file: str | None = None,
    to_indexed: bool = False,
    dithering: Dithering = "none",
) -> dict:
    """Replace the palette from a list of hex colors or a palette file (.gpl, .pal, .png,
    .aseprite). With to_indexed=True the sprite is converted to indexed mode and every
    pixel snaps to its nearest palette color."""
    return aseprite.lua(
        "set_palette", path=_edit(path), colors=colors,
        palette_file=_in(palette_file) if palette_file else None,
        to_indexed=to_indexed, dithering=dithering,
    )  # fmt: skip


@tool()
def palette_swap(path: str, mapping: dict[str, str], out_path: str | None = None) -> dict:
    """Recolor exact colors across all layers and frames, e.g. {"#38b764": "#b13e53"}.
    Writes to `out_path`, or overwrites the source when omitted. Useful for character
    variants, team colors and seasonal tilesets. The result is a placeholder; a final-art
    source can be recolored only into a new `out_path`."""
    return aseprite.lua(
        "palette_swap", path=_in(path) if out_path else _edit(path), mapping=mapping,
        out_path=_new(out_path) if out_path else None,
    )  # fmt: skip


@tool()
def import_image(
    src: str,
    out_path: str,
    width: int | None = None,
    height: int | None = None,
    colors: list[str] | None = None,
    max_colors: int | None = None,
    dithering: Dithering = "none",
) -> dict:
    """Import a PNG, JPG or GIF as an .aseprite file.

    Resizes with nearest-neighbor sampling (give only width or height to keep the aspect
    ratio), then snaps to a fixed palette (`colors`) or quantizes to `max_colors`. The new
    file is marked as a placeholder.
    """
    return aseprite.lua(
        "import_image", src=_in(src), out_path=_new(out_path), width=width, height=height,
        colors=colors, max_colors=max_colors, dithering=dithering,
    )  # fmt: skip


def _read_frames(path: str, layer: str | None) -> tuple[dict, list[bytes]]:
    """Sprite info plus every frame as RGBA bytes."""
    with tempfile.TemporaryDirectory(prefix="aseprite-mcp-") as tmp:
        raw = Path(tmp) / "frames.rgba"
        info = aseprite.lua("read_frames", path=_in(path), out_raw=str(raw), layer=layer)
        data = raw.read_bytes()
    size = info["width"] * info["height"] * 4
    return info, [data[i * size : (i + 1) * size] for i in range(len(info["frames"]))]


def _check_frame(frame: int, count: int) -> None:
    if not 1 <= frame <= count:
        raise ValueError(f"frame {frame} does not exist (the sprite has frames 1-{count})")


def _playback(info: dict, tag: str | None) -> tuple[list[int], bool]:
    """Frame numbers in playback order, and whether they loop. Without a tag, all frames."""
    if tag is None:
        return list(range(1, len(info["frames"]) + 1)), False
    found = next((t for t in info["tags"] or [] if t["name"] == tag), None)
    if found is None:
        names = ", ".join(t["name"] for t in info["tags"] or []) or "none"
        raise ValueError(f"tag '{tag}' not found (tags: {names})")
    order = godot.frame_order(found["from"], found["to"], found["direction"])
    return order, found.get("repeats", 0) == 0


@tool(read_only=True)
def preview(
    path: str,
    frame: int | None = None,
    scale: int | None = None,
    tag: str | None = None,
    onion: bool = False,
    grid: bool = False,
    tiled: bool = False,
    rect: list[int] | None = None,
    background: str | None = None,
    layer: str | None = None,
    columns: int | None = None,
    silhouette: bool = False,
) -> Image:
    """Render the sprite as a PNG image, to check your work after drawing.

    Shows every frame, labelled with its number and duration; `frame` shows just one, and
    `tag` shows an animation's frames in playback order. `scale` defaults to as large as
    is useful: up to 8, or 16 with grid or rect.

      onion=True   ghosts the previous frame in red and the next in blue, to judge motion;
                   ghosts show only where the frame is transparent, so measure exact
                   positions with measure_frames
      silhouette   True paints every pixel one flat color, to check the shape reads
      grid=True    pixel grid with x and y coordinates
      tiled=True   repeats each frame 3x3, to find seams in tiles and backgrounds
      rect         [x, y, w, h] to look closely at one region
      background   '#rrggbb' to test against a game color (default: grey checkerboard)
      layer        show one layer alone, even if hidden
      columns      frames per row
    """
    color = render.parse_color(background) if background else None
    info, frames = _read_frames(path, layer)
    sequence, loops = _playback(info, tag)

    def neighbour(position: int, step: int) -> bytes | None:
        other = position + step
        if not loops and not 0 <= other < len(sequence):
            return None
        number = sequence[other % len(sequence)]
        return None if number == sequence[position] else frames[number - 1]

    shown = list(range(len(sequence)))
    if frame is not None:
        _check_frame(frame, len(frames))
        if frame not in sequence:
            raise ValueError(f"frame {frame} is not part of tag '{tag}'")
        shown = [sequence.index(frame)]
    cells = []
    for position in shown:
        number = sequence[position]
        label = f"{number}  {info['frames'][number - 1]['duration_ms']}ms"
        cells.append(
            render.Cell(
                frame=frames[number - 1],
                label=label if len(shown) > 1 else "",
                previous=neighbour(position, -1) if onion else None,
                following=neighbour(position, 1) if onion else None,
            )
        )
    png = render.render(
        cells, info["width"], info["height"],
        scale=scale, rect=render.check_rect(rect, info["width"], info["height"]),
        background=color, grid=grid, tiled=tiled, columns=columns, silhouette=silhouette,
    )  # fmt: skip
    return Image(data=png, format="png")


@tool(read_only=True)
def read_pixels(
    path: str, frame: int = 1, layer: str | None = None, rect: list[int] | None = None
) -> dict:
    """Read exact pixels as text, in the format of draw's `rows` op: {x, y, rows, key},
    with '.' for transparent.

    By default the visible layers are flattened. To edit, pass the `layer` you will draw
    on, change the returned strings and send them back as a `rows` op; '.' there leaves a
    pixel unchanged, so put {"op":"clear"} first when removing pixels (only when you read
    the whole canvas). `rect` is [x, y, w, h], at most 128x128.
    """
    info, frames = _read_frames(path, layer)
    _check_frame(frame, len(frames))
    region = render.check_rect(rect, info["width"], info["height"])
    return render.to_rows(frames[frame - 1], info["width"], region, info["palette"] or [])


@tool(read_only=True)
def measure_frames(
    path: str, tag: str | None = None, layer: str | None = None, row: int | None = None
) -> dict:
    """Measure every frame, to check that positions and sizes agree between frames.

    For each frame, in `tag` playback order, returns `bbox` [x, y, w, h] of the painted
    pixels and `on_row`, the [first_x, last_x] of each painted stretch on one row. `row`
    defaults to the lowest painted row, so `on_row` shows where the planted feet are: in a
    walk they should move in equal steps. Pass `layer` to follow one limb or part alone.
    """
    info, frames = _read_frames(path, layer)
    sequence, _ = _playback(info, tag)
    chosen, measured = render.measure(
        [frames[n - 1] for n in sequence], info["width"], info["height"], row
    )
    return {
        "row": chosen,
        "frames": [{"frame": n, **found} for n, found in zip(sequence, measured, strict=True)],
    }


@tool(read_only=True)
def art_guide(topic: GuideTopic) -> str:
    """Short practical advice on making good pixel art. Read the relevant topic before
    creating or reviewing an asset:

      pixel_art   silhouette, shading, outlines and clean lines
      color       palettes, ramps and contrast
      animation   timing and poses for characters, effects and UI
      tiles_ui    seamless tiles, backgrounds and UI panels
      game_pieces item and icon sets, cards, boards and pieces
    """
    return (GUIDES / f"{topic}.md").read_text(encoding="utf-8")


# --------------------------------------------------------------------------- export


@tool(idempotent=True)
def export_spritesheet(
    path: str,
    out_png: str,
    out_json: str | None = None,
    sheet_type: Literal["packed", "horizontal", "vertical", "rows", "columns"] = "packed",
    tag: str | None = None,
    layer: str | None = None,
    scale: int = 1,
    padding: int = 1,
    trim: bool = False,
    columns: int | None = None,
) -> dict:
    """Export a sprite sheet PNG, plus optional Aseprite JSON (frame rectangles, durations,
    tags). Filter by `tag` or `layer`. Keep scale=1 for Godot and scale the viewport
    instead. Exports of a placeholder sprite are marked as placeholders too."""
    src = Path(_in(path))
    png = Path(_out(out_png))
    data = Path(_out(out_json)) if out_json else None
    is_placeholder = placeholder.is_placeholder(src)
    placeholder.guard_export([png, *([data] if data else [])], is_placeholder)
    sheet = aseprite.export_sheet(
        src, png, data, sheet_type=sheet_type, tag=tag, layer=layer,
        scale=scale, padding=padding, trim=trim, columns=columns,
    )  # fmt: skip
    if is_placeholder:
        for file in (png, data):
            if file:
                placeholder.mark(file)
    project = recipes.project_of(src)
    if project and png.is_relative_to(project) and not (tag or layer):
        inside = data is not None and data.is_relative_to(project)
        recipes.record(project, src, {
            "type": "spritesheet",
            "out_png": png.relative_to(project).as_posix(),
            "out_json": data.relative_to(project).as_posix() if inside else None,
            "sheet_type": sheet_type, "scale": scale, "padding": padding, "trim": trim,
            "columns": columns,
        })  # fmt: skip
    result: dict[str, Any] = {"png": str(png), "placeholder": is_placeholder}
    if sheet:
        result.update(
            json=str(data),
            frames=len(sheet["frames"]),
            size=sheet["meta"]["size"],
            tags=[t["name"] for t in sheet["meta"].get("frameTags", [])],
        )
    return result


@tool(idempotent=True)
def export_gif(path: str, out_gif: str, tag: str | None = None, scale: int = 6) -> dict:
    """Export an animated GIF, so a person can watch the motion; you will not see it move.

    Plays `tag` (default: all frames) with the sprite's frame durations, enlarged by
    `scale`. Godot does not import GIFs: use export_godot_spriteframes for the game.
    The GIF of a placeholder sprite is marked as a placeholder too.
    """
    src = Path(_in(path))
    gif = Path(_out(out_gif))
    if gif.suffix.lower() != ".gif":
        raise ValueError("out_gif must end in .gif")
    if scale < 1:
        raise ValueError("scale must be at least 1")
    order, _ = _playback(aseprite.lua("sprite_info", path=str(src)), tag)
    is_placeholder = placeholder.is_placeholder(src)
    placeholder.guard_export([gif], is_placeholder)
    aseprite.lua("export_gif", path=str(src), out_gif=str(gif), order=order, scale=scale)
    if is_placeholder:
        placeholder.mark(gif)
    return {"gif": str(gif), "placeholder": is_placeholder}


def _project_file(project: Path, relative: str) -> Path:
    """A path recorded relative to the project, refused if it points outside it."""
    path = (project / relative).resolve()
    if not path.is_relative_to(project.resolve()):
        raise ValueError(f"'{relative}' must be inside the Godot project")
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _target_folder(project: Path, target_dir: str, name: str) -> Path:
    folder = (project / target_dir).resolve()
    if not folder.is_relative_to(project.resolve()):
        raise ValueError(f"target_dir '{target_dir}' must be inside the Godot project")
    if Path(name).name != name:
        raise ValueError(f"name '{name}' must be a plain file name without folders")
    return folder


def _export_spriteframes(src: Path, project: Path, target_dir: str, name: str, padding: int = 1):
    folder = _target_folder(project, target_dir, name)
    png, tres = folder / f"{name}.png", folder / f"{name}.tres"
    is_placeholder = placeholder.is_placeholder(src)
    placeholder.guard_export([png, tres], is_placeholder)
    folder.mkdir(parents=True, exist_ok=True)
    layers: tuple[str, ...] = ()
    boxes = None
    if b"box:" in src.read_bytes():  # layer names are stored uncompressed
        found = aseprite.lua("box_layers", path=str(src))
        layers, boxes = tuple(found["layers"] or ()), found["boxes"] or None
    with tempfile.TemporaryDirectory(prefix="aseprite-mcp-") as tmp:
        sheet = aseprite.export_sheet(
            src, png, Path(tmp) / "sheet.json", padding=padding, ignore_layers=layers
        )
    if is_placeholder:
        placeholder.mark(png)
    text, animations = godot.spriteframes_tres(
        sheet, godot.res_path(project, png), placeholder=is_placeholder, boxes=boxes
    )
    tres.write_text(text, encoding="utf-8")
    recipes.record(project, src, {
        "type": "spriteframes", "target_dir": folder.relative_to(project.resolve()).as_posix(),
        "name": name, "padding": padding,
    })  # fmt: skip
    return {
        "png": godot.res_path(project, png),
        "spriteframes": godot.res_path(project, tres),
        "animations": animations,
        "placeholder": is_placeholder,
    }


@tool(idempotent=True)
def export_godot_spriteframes(
    path: str,
    godot_project: str,
    target_dir: str = "assets/sprites",
    name: str | None = None,
    padding: int = 1,
) -> dict:
    """Export a sprite into a Godot 4 project as <name>.png plus <name>.tres (SpriteFrames).

    Each Aseprite tag becomes an animation with per-frame timing preserved; reverse and
    ping-pong directions are baked into the frame order, and tags with a repeat count do
    not loop. Assign the .tres to an AnimatedSprite2D.

    Exports of a placeholder sprite are marked as placeholders. Final art exported later
    with the same `target_dir` and `name` replaces them in place, so scenes keep working;
    a placeholder export never overwrites a final one.
    """
    src = Path(_in(path))
    return _export_spriteframes(
        src, _godot_project(godot_project), target_dir, name or src.stem, padding
    )


@tool(idempotent=True)
def export_tileset(
    path: str,
    out_png: str,
    tile_w: int | None = None,
    tile_h: int | None = None,
    layer: str | None = None,
    frame: int = 1,
    extrude: int = 1,
    columns: int | None = None,
    godot_project: str | None = None,
    collision: dict[str, Any] | None = None,
    terrains: list[dict[str, Any]] | None = None,
) -> dict:
    """Export a tileset PNG with `extrude` pixels of edge padding around each tile, which
    prevents seams when tiles are scaled.

    The source is a tilemap layer's tileset (pass `layer`), or the flattened `frame`
    sliced into a tile_w x tile_h grid. When `godot_project` is given, `out_png` must be
    inside it and a matching TileSet .tres is written next to the PNG. Exports of a
    placeholder sprite are marked as placeholders too.

    These two need `godot_project`; tiles are named [column, row] in the exported atlas:
      collision  {"solid": "all" or [[0,0],...], "one_way": [[1,0]],
                  "shapes": [{"tile":[2,0], "points":[[0,16],[16,0],[16,16]]}]}
                 on physics layer 0; points are pixels from the tile's top-left.
      terrains   [{"name":"grass","layout":"blob","origin":[0,0]}] for autotiling; see
                 create_terrain_tiles.

    Re-exporting rewrites the .tres, so define collision and terrains here rather than by
    editing the file in Godot.
    """
    args.check_names(collision or {}, args.COLLISION, "collision")
    args.check_items((collision or {}).get("shapes"), args.SHAPE, "collision.shapes")
    args.check_items(terrains, args.TERRAIN, "terrains")
    return _export_tileset(
        Path(_in(path)), Path(_out(out_png)),
        _godot_project(godot_project) if godot_project else None,
        collision=collision, terrains=terrains, tile_w=tile_w, tile_h=tile_h, layer=layer,
        frame=frame, extrude=extrude, columns=columns,
    )  # fmt: skip


def _export_tileset(
    src: Path,
    png: Path,
    project: Path | None,
    *,
    collision: dict[str, Any] | None = None,
    terrains: list[dict[str, Any]] | None = None,
    **grid: Any,
) -> dict:
    if (collision or terrains) and not project:
        raise ValueError("collision and terrains need godot_project, which writes the TileSet")
    tres = png.with_suffix(".tres")
    is_placeholder = placeholder.is_placeholder(src)
    placeholder.guard_export([png, *([tres] if project else [])], is_placeholder)
    resource = godot.res_path(project, png) if project else ""
    # Build in a temporary folder so a bad spec leaves the previous export intact.
    with tempfile.TemporaryDirectory(prefix="aseprite-mcp-") as tmp:
        staged = Path(tmp) / png.name
        info = aseprite.lua("export_tileset", path=str(src), out_png=str(staged), **grid)
        info.update(png=str(png), placeholder=is_placeholder)
        text = None
        if project:
            text = godot.tileset_tres(
                resource,
                (info["tile_w"], info["tile_h"]),
                info["extrude"],
                [tuple(t) for t in info["tiles"]],
                collision=collision,
                terrains=terrains,
                placeholder=is_placeholder,
            )
        if is_placeholder:
            placeholder.mark(staged)
        png.write_bytes(staged.read_bytes())
    if project and text:
        tres.write_text(text, encoding="utf-8")
        info["tileset"] = godot.res_path(project, tres)
        recipes.record(project, src, {
            "type": "tileset", "out_png": resource.removeprefix("res://"),
            "collision": collision, "terrains": terrains,
            **{k: v for k, v in grid.items() if v is not None},
        })  # fmt: skip
    return info


@tool(idempotent=True)
def export_stylebox(
    path: str,
    godot_project: str,
    target_dir: str = "assets/ui",
    name: str | None = None,
    margins: list[int] | None = None,
    tile: bool = False,
) -> dict:
    """Export a UI panel or button as a nine-slice: <name>.png plus <name>.tres
    (StyleBoxTexture), for Panel, Button and other Control theme styles.

    `margins` is [left, top, right, bottom] in pixels: the border that is never
    stretched. Omit it to use the sprite's slice that has a "center" (see modify_sprite).
    tile=True repeats the edges and centre instead of stretching them.
    """
    src = Path(_in(path))
    return _export_stylebox(
        src, _godot_project(godot_project), target_dir, name or src.stem, margins, tile
    )


def _export_stylebox(
    src: Path,
    project: Path,
    target_dir: str,
    name: str,
    margins: list[int] | None = None,
    tile: bool = False,
) -> dict:
    folder = _target_folder(project, target_dir, name)
    png, tres = folder / f"{name}.png", folder / f"{name}.tres"
    is_placeholder = placeholder.is_placeholder(src)
    placeholder.guard_export([png, tres], is_placeholder)
    resolved = margins
    if resolved is None:
        info = aseprite.lua("sprite_info", path=str(src))
        panel = next((s for s in info["slices"] or [] if "center" in s), None)
        if panel is None:
            raise ValueError("give margins, or add a slice with a 'center' using modify_sprite")
        x, y, w, h = panel["center"]
        left, top = panel["bounds"][0] + x, panel["bounds"][1] + y
        resolved = [left, top, info["width"] - left - w, info["height"] - top - h]
    if len(resolved) != 4:
        raise ValueError("margins must be [left, top, right, bottom]")
    folder.mkdir(parents=True, exist_ok=True)
    aseprite.export_sheet(src, png, sheet_type="horizontal", padding=0, frame=1)
    if is_placeholder:
        placeholder.mark(png)
    tres.write_text(
        godot.stylebox_tres(
            godot.res_path(project, png), tuple(resolved), tile=tile, placeholder=is_placeholder
        ),
        encoding="utf-8",
    )
    recipes.record(project, src, {
        "type": "stylebox", "target_dir": folder.relative_to(project.resolve()).as_posix(),
        "name": name, "margins": margins, "tile": tile,
    })  # fmt: skip
    return {
        "png": godot.res_path(project, png),
        "stylebox": godot.res_path(project, tres),
        "margins": resolved,
        "placeholder": is_placeholder,
    }


@tool(idempotent=True)
def export_bitmap_font(
    path: str,
    godot_project: str,
    characters: str,
    glyph_w: int,
    glyph_h: int,
    target_dir: str = "assets/fonts",
    name: str | None = None,
    monospace: bool = False,
    spacing: int = 1,
    baseline: int | None = None,
) -> dict:
    """Export a bitmap font as <name>.png plus <name>.fnt, which Godot imports as a font.

    Draw the glyphs on a grid of glyph_w x glyph_h cells, left-aligned in each cell, in
    reading order matching `characters` (e.g. "0123456789"). Unless monospace=True, each
    glyph advances by its painted width plus `spacing`; an empty cell such as a space
    advances half a cell. `baseline` is the pixels from a cell's top to the baseline
    (default glyph_h).
    """
    src = Path(_in(path))
    return _export_bitmap_font(
        src, _godot_project(godot_project), target_dir, name or src.stem,
        characters=characters, glyph_w=glyph_w, glyph_h=glyph_h, monospace=monospace,
        spacing=spacing, baseline=baseline,
    )  # fmt: skip


def _export_bitmap_font(
    src: Path,
    project: Path,
    target_dir: str,
    name: str,
    *,
    characters: str,
    glyph_w: int,
    glyph_h: int,
    monospace: bool = False,
    spacing: int = 1,
    baseline: int | None = None,
) -> dict:
    folder = _target_folder(project, target_dir, name)
    png, fnt = folder / f"{name}.png", folder / f"{name}.fnt"
    is_placeholder = placeholder.is_placeholder(src)
    placeholder.guard_export([png, fnt], is_placeholder)
    if not characters or len(set(characters)) != len(characters):
        raise ValueError("characters must be a non-empty string without repeats")
    grid = aseprite.lua(
        "glyph_widths", path=str(src), glyph_w=glyph_w, glyph_h=glyph_h, count=len(characters)
    )
    glyphs = []
    for i, (char, width) in enumerate(zip(characters, grid["widths"], strict=True)):
        painted = width + spacing if width else max(1, glyph_w // 2)
        advance = glyph_w if monospace else painted
        x, y = (i % grid["columns"]) * glyph_w, (i // grid["columns"]) * glyph_h
        glyphs.append((char, x, y, advance))
    folder.mkdir(parents=True, exist_ok=True)
    aseprite.export_sheet(src, png, sheet_type="horizontal", padding=0, frame=1)
    if is_placeholder:
        placeholder.mark(png)
    fnt.write_text(
        godot.bmfont(
            png.name,
            (grid["width"], grid["height"]),
            (glyph_w, glyph_h),
            glyphs,
            base=glyph_h if baseline is None else baseline,
            face=placeholder.MARKER if is_placeholder else name,
        ),
        encoding="utf-8",
    )
    recipes.record(project, src, {
        "type": "font", "target_dir": folder.relative_to(project.resolve()).as_posix(),
        "name": name, "characters": characters, "glyph_w": glyph_w, "glyph_h": glyph_h,
        "monospace": monospace, "spacing": spacing, "baseline": baseline,
    })  # fmt: skip
    return {
        "png": godot.res_path(project, png),
        "font": godot.res_path(project, fnt),
        "glyphs": len(glyphs),
        "placeholder": is_placeholder,
    }


def _apply_recipe(src: Path, project: Path, recipe: dict[str, Any]) -> tuple[str, bool]:
    """Repeat a recorded export; returns the main output and whether it is a placeholder."""
    args = dict(recipe)
    kind = args.pop("type")
    if kind == "spriteframes":
        result = _export_spriteframes(src, project, **args)
        return result["spriteframes"], result["placeholder"]
    if kind == "tileset":
        png = _project_file(project, args.pop("out_png"))
        result = _export_tileset(src, png, project, **args)
        return result["tileset"], result["placeholder"]
    if kind == "stylebox":
        result = _export_stylebox(src, project, **args)
        return result["stylebox"], result["placeholder"]
    if kind == "font":
        result = _export_bitmap_font(src, project, **args)
        return result["font"], result["placeholder"]
    if kind == "spritesheet":
        png = _project_file(project, args.pop("out_png"))
        data = args.pop("out_json", None)
        result = export_spritesheet(
            str(src), str(png), str(_project_file(project, data)) if data else None, **args
        )
        return godot.res_path(project, png), result["placeholder"]
    raise ValueError(f"unknown export type '{kind}' in {recipes.MANIFEST}")


@tool(idempotent=True)
def batch_export(src_dir: str, godot_project: str, target_dir: str = "assets/sprites") -> dict:
    """Re-export every .aseprite/.ase file under `src_dir` (recursively) into the Godot
    project. Failures are reported per file without stopping the batch.

    A source under art/placeholder/ or art/final/ is exported the way it was last
    exported (animation, tileset, UI panel, font or sprite sheet), as recorded in
    art/exports.json. Other sources become SpriteFrames under `target_dir`, mirroring the
    folder structure.

    Run it on art/final/ to drop final art in over the placeholders. A placeholder whose
    export already holds final art is listed under `kept_final` instead of overwriting it."""
    root = Path(_in(src_dir))
    project = _godot_project(godot_project)
    exported: list[str] = []
    placeholders: list[str] = []
    kept_final: list[str] = []
    failed: dict[str, str] = {}
    for file in sorted([*root.rglob("*.aseprite"), *root.rglob("*.ase")]):
        try:
            recipe = recipes.lookup(project, file) or {
                "type": "spriteframes",
                "target_dir": str(Path(target_dir) / file.parent.relative_to(root)),
                "name": file.stem,
                "padding": 1,
            }
            output, is_placeholder = _apply_recipe(file, project, recipe)
        except placeholder.FinalArtError:
            kept_final.append(str(file))
        except Exception as e:
            failed[str(file)] = f"{type(e).__name__}: {e}"
        else:
            exported.append(output)
            if is_placeholder:
                placeholders.append(output)
    return {
        "exported": exported,
        "placeholders": placeholders,
        "kept_final": kept_final,
        "failed": failed,
    }


@tool(read_only=True)
def placeholder_report(paths: list[str]) -> dict:
    """List every AI-generated placeholder under the given files or folders: .aseprite
    sources, PNGs, Godot .tres resources and sprite sheet JSON. Each entry includes the
    sizes and animation names a final replacement must match. Point it at a game project
    to see what still needs final art before release."""
    return placeholder.report([Path(_in(p)) for p in paths])


@tool()
def run_lua(code: str, params: dict[str, Any] | None = None) -> dict:
    """Run arbitrary Aseprite Lua. Disabled unless ASEPRITE_MCP_ALLOW_LUA=1.

    `code` is the body of `function(params)` and may return a JSON-serializable value,
    which is returned as {"result": value}. Files saved by this code are NOT marked as
    placeholders automatically; set sprite.properties.aseprite_mcp_placeholder = true.
    The full Aseprite scripting API is available: https://aseprite.org/api
    """
    if not settings.allow_lua:
        raise PermissionError(
            "run_lua is disabled. Set ASEPRITE_MCP_ALLOW_LUA=1 in the MCP server configuration."
        )
    with tempfile.TemporaryDirectory(prefix="aseprite-mcp-") as tmp:
        script = Path(tmp) / "run_lua.lua"
        script.write_text(
            f"local C = dofile(app.params.lib)\nC.run(function(params)\n{code}\nend)\n",
            encoding="utf-8",
        )
        return {"result": aseprite.lua(script, **(params or {}))}


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
