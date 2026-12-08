"""Reject arguments and keys that would otherwise be ignored.

A model that misspells a name, or invents one, must be told: silently dropping it gives a
wrong result that looks like success. Each message lists what is accepted.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

_REGION = ("x", "y", "w", "h")

DRAW_OPS: dict[str, tuple[str, ...]] = {
    "pixels": ("points", "color"),
    "rect": (*_REGION, "color", "fill"),
    "line": ("x1", "y1", "x2", "y2", "color"),
    "circle": ("cx", "cy", "r", "color", "fill"),
    "rows": ("x", "y", "rows", "key"),
    "clear": ("color",),
    "fill": ("x", "y", "color"),
    "ellipse": (*_REGION, "color", "fill"),
    "polygon": ("points", "color", "fill"),
    "outline": ("color",),
    "flip": ("axis", *_REGION),
    "shift": ("dx", "dy", "wrap", *_REGION),
    "rotate": ("angle", *_REGION),
    "paste": ("x", "y", "src", "src_frame", "src_layer", "rect", "flip_x", "flip_y"),
}

MODIFY_OPS: dict[str, tuple[str, ...]] = {
    "delete_frames": ("frames",),
    "move_frame": ("frame", "to"),
    "delete_layer": ("layer",),
    "rename_layer": ("layer", "name"),
    "set_layer": ("layer", "visible", "opacity"),
    "delete_tag": ("name",),
    "set_slice": ("name", *_REGION, "pivot", "center"),
    "delete_slice": ("name",),
    "resize_canvas": ("width", "height", "offset_x", "offset_y"),
}

TONE = ("note", "ms", "wave", "to", "volume")
COLLISION = ("solid", "one_way", "shapes")
SHAPE = ("tile", "points")
TERRAIN = ("name", "layout", "origin")


def check_names(
    given: Iterable[str], accepted: Sequence[str], where: str, what: str = "key"
) -> None:
    unknown = [name for name in given if name not in accepted]
    if unknown:
        listed = ", ".join(f"'{name}'" for name in unknown)
        raise ValueError(
            f"{where} has no {what} {listed}. Accepted: {', '.join(accepted) or 'none'}"
        )


def check_ops(ops: Sequence[Mapping[str, Any]], known: Mapping[str, Sequence[str]]) -> None:
    """Check every op before any is applied. An unknown `op` is reported by the script."""
    for index, op in enumerate(ops):
        kind = op.get("op")
        if kind in known:
            check_names(op, ("op", *known[kind]), f"ops[{index}] ({kind})")


def check_items(
    items: Sequence[Mapping[str, Any]] | None, accepted: Sequence[str], where: str
) -> None:
    for index, item in enumerate(items or []):
        check_names(item, accepted, f"{where}[{index}]")


def check_call(tool: str, arguments: Mapping[str, Any]) -> None:
    """Combinations in which an accepted argument would have no effect."""
    given = {name for name, value in arguments.items() if value is not None}
    if tool == "draw" and "frames" in given and "frame" in given:
        raise ValueError("give frame or frames, not both")
    ranged = given & {"duration_from", "duration_to"}
    if tool == "add_frames" and ranged and "duration_ms" not in given:
        raise ValueError("duration_from and duration_to need duration_ms")
    sheet = arguments.get("sheet_type", "packed")
    wraps = sheet in ("horizontal", "rows", "columns")
    if tool == "export_spritesheet" and "columns" in given and not wraps:
        raise ValueError("columns needs sheet_type 'rows', 'columns' or 'horizontal'")
