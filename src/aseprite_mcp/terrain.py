"""Autotile layouts: which neighbours each tile of a terrain sheet connects to.

The same table drives both the placeholder art (`create_terrain_tiles`) and the Godot
terrain peering bits (`export_tileset`), so the two can never disagree.

    blob    47 tiles in an 8x6 block; Godot "match corners and sides"
    sides   16 tiles in a 4x4 block; Godot "match sides" (paths, pipes, simple platforms)
"""

from __future__ import annotations

from dataclasses import dataclass

SIDES = ("top", "right", "bottom", "left")
# Each corner counts only when both of its neighbouring sides are connected.
CORNERS = {
    "top_right": ("top", "right"),
    "bottom_right": ("bottom", "right"),
    "bottom_left": ("bottom", "left"),
    "top_left": ("top", "left"),
}


@dataclass(frozen=True)
class Layout:
    columns: int
    rows: int
    mode: int
    """Godot TileSet.TerrainMode."""
    tiles: tuple[frozenset[str], ...]
    """Connected neighbours of each tile, in reading order."""

    def cells(self) -> list[tuple[int, int, frozenset[str]]]:
        return [(i % self.columns, i // self.columns, t) for i, t in enumerate(self.tiles)]


def _combinations(corners: bool) -> tuple[frozenset[str], ...]:
    tiles = []
    for mask in range(16):
        sides = {s for i, s in enumerate(SIDES) if mask & (1 << i)}
        possible = [c for c, needs in CORNERS.items() if sides.issuperset(needs)] if corners else []
        for sub in range(1 << len(possible)):
            tiles.append(frozenset(sides | {c for i, c in enumerate(possible) if sub & (1 << i)}))
    return tuple(tiles)


LAYOUTS = {
    "blob": Layout(columns=8, rows=6, mode=0, tiles=_combinations(corners=True)),
    "sides": Layout(columns=4, rows=4, mode=2, tiles=_combinations(corners=False)),
}


def layout(name: str) -> Layout:
    if name not in LAYOUTS:
        raise ValueError(f"unknown terrain layout '{name}' (use {' or '.join(LAYOUTS)})")
    return LAYOUTS[name]


def peering_bit(neighbour: str) -> str:
    """Godot's property name for a neighbour, e.g. 'top' -> 'top_side'."""
    return f"{neighbour}_{'corner' if neighbour in CORNERS else 'side'}"


def draw_ops(name: str, tile: int, fill: str, edge: str, border: int) -> list[dict]:
    """Drawing ops that paint a whole terrain block: `fill` bodies with an `edge` border
    wherever a tile does not connect to its neighbour."""
    if not 1 <= border <= tile // 2:
        raise ValueError(f"border must be between 1 and {tile // 2} for {tile}px tiles")
    chosen = layout(name)
    ops: list[dict] = []

    def rect(x: int, y: int, w: int, h: int, color: str) -> None:
        ops.append({"op": "rect", "x": x, "y": y, "w": w, "h": h, "color": color, "fill": True})

    far = tile - border
    strips = {
        "top": (0, 0, tile, border),
        "right": (far, 0, border, tile),
        "bottom": (0, far, tile, border),
        "left": (0, 0, border, tile),
    }
    inner = {
        "top_right": (far, 0),
        "bottom_right": (far, far),
        "bottom_left": (0, far),
        "top_left": (0, 0),
    }
    for column, row, joined in chosen.cells():
        x, y = column * tile, row * tile
        rect(x, y, tile, tile, fill)
        for side, (dx, dy, w, h) in strips.items():
            if side not in joined:
                rect(x + dx, y + dy, w, h, edge)
        if name == "blob":  # inner corners: both sides connect, the diagonal does not
            for corner, (dx, dy) in inner.items():
                if corner not in joined and joined.issuperset(CORNERS[corner]):
                    rect(x + dx, y + dy, border, border, edge)
    return ops
