"""Turn raw sprite frames into what a model can check: an image, a text grid or numbers.

Frames arrive as RGBA bytes, row by row, as written by `lua/read_frames.lua`.
"""

from __future__ import annotations

import struct
import zlib
from collections.abc import Sequence
from dataclasses import dataclass, replace

from aseprite_mcp import font

RGB = tuple[int, int, int]
Rect = tuple[int, int, int, int]

AUTO_SIZE = 1568  # the largest side chosen automatically; vision models shrink larger images
MAX_SIZE = 4096
MAX_SCALE = 8
CLOSE_UP_SCALE = 16  # for a grid or a region, where single pixels matter
GAP = 8
LABEL_SCALE = 2
CHECKER = ((136, 136, 136), (152, 152, 152))
CHECKER_CELL = 4  # source pixels
SURROUND: RGB = (32, 32, 36)
INK: RGB = (235, 235, 235)
ONION_PREVIOUS: RGB = (255, 40, 40)
ONION_NEXT: RGB = (40, 110, 255)
ONION_ALPHA = 110
SILHOUETTE: RGB = (24, 24, 28)
SILHOUETTE_BACKGROUND: RGB = (208, 208, 200)

# '.' and ' ' mean "leave unchanged" in the draw tool, so they are never used as keys.
KEY_CHARS = (
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!#$%&()*+,-/:;<=>?@[]^_{|}~"
)
MAX_READ_PIXELS = 128 * 128


def check_rect(rect: Sequence[int] | None, width: int, height: int) -> Rect:
    """`rect` as (x, y, w, h), or the whole canvas when it is None."""
    if rect is None:
        return 0, 0, width, height
    if len(rect) != 4:
        raise ValueError("rect must be [x, y, w, h]")
    x, y, w, h = rect
    if x < 0 or y < 0 or w < 1 or h < 1 or x + w > width or y + h > height:
        raise ValueError(f"rect {list(rect)} is outside the {width}x{height} canvas")
    return x, y, w, h


def parse_color(text: str) -> RGB:
    digits = text.removeprefix("#")
    try:
        if len(digits) != 6:
            raise ValueError
        value = bytes.fromhex(digits)
    except ValueError:
        raise ValueError(f"bad color '{text}' (use #rrggbb)") from None
    return value[0], value[1], value[2]


# --------------------------------------------------------------------------- text grid


def to_rows(frame: bytes, width: int, rect: Rect, palette: Sequence[str]) -> dict:
    """Describe a region in the format of the draw tool's `rows` op.

    Keys follow palette order, so the same color usually keeps its character from one
    frame to the next.
    """
    x0, y0, w, h = rect
    if w * h > MAX_READ_PIXELS:
        raise ValueError(f"{w}x{h} is too large to read as text; pass rect, at most 128x128")
    grid: list[list[str | None]] = []
    for y in range(y0, y0 + h):
        row: list[str | None] = []
        for x in range(x0, x0 + w):
            r, g, b, a = frame[(y * width + x) * 4 : (y * width + x) * 4 + 4]
            if a == 0:
                row.append(None)
            else:
                row.append(f"#{r:02x}{g:02x}{b:02x}" + ("" if a == 255 else f"{a:02x}"))
        grid.append(row)
    order = {color.lower(): i for i, color in reversed(list(enumerate(palette)))}
    used = sorted(
        {color for row in grid for color in row if color is not None},
        key=lambda c: (order.get(c, len(order)), c),
    )
    if len(used) > len(KEY_CHARS):
        raise ValueError(
            f"{len(used)} colors in this region, more than {len(KEY_CHARS)} keys; "
            "pass a smaller rect or reduce the palette"
        )
    chars = dict(zip(used, KEY_CHARS, strict=False))
    return {
        "x": x0,
        "y": y0,
        "rows": ["".join("." if c is None else chars[c] for c in row) for row in grid],
        "key": {char: color for color, char in chars.items()},
    }


# --------------------------------------------------------------------------- measurement


def _runs(frame: bytes, width: int, y: int) -> list[list[int]]:
    """[first_x, last_x] of each unbroken stretch of painted pixels on row `y`."""
    runs: list[list[int]] = []
    for x in range(width):
        if not frame[(y * width + x) * 4 + 3]:
            continue
        if runs and runs[-1][1] == x - 1:
            runs[-1][1] = x
        else:
            runs.append([x, x])
    return runs


def _bounds(frame: bytes, width: int) -> list[int] | None:
    """[x, y, w, h] around the painted pixels, or None for an empty frame."""
    painted = [i for i, alpha in enumerate(frame[3::4]) if alpha]
    if not painted:
        return None
    xs = [i % width for i in painted]
    left, top, bottom = min(xs), painted[0] // width, painted[-1] // width
    return [left, top, max(xs) - left + 1, bottom - top + 1]


def measure(
    frames: Sequence[bytes], width: int, height: int, row: int | None = None
) -> tuple[int | None, list[dict]]:
    """Each frame's bounds and painted runs on one shared row.

    `row` defaults to the lowest row painted in any of the frames, which for a character
    is where the planted feet are.
    """
    if row is not None and not 0 <= row < height:
        raise ValueError(f"row {row} is outside the canvas (rows 0-{height - 1})")
    boxes = [_bounds(frame, width) for frame in frames]
    if row is None:
        row = max((box[1] + box[3] - 1 for box in boxes if box), default=None)
    return row, [
        {"bbox": box, "on_row": [] if row is None else _runs(frame, width, row)}
        for frame, box in zip(frames, boxes, strict=True)
    ]


# --------------------------------------------------------------------------- preview


class Canvas:
    """An opaque RGB image with just enough drawing to lay out a preview."""

    def __init__(self, width: int, height: int, color: RGB) -> None:
        self.width, self.height = width, height
        self.data = bytearray(bytes(color) * (width * height))

    def fill(self, x: int, y: int, w: int, h: int, color: RGB) -> None:
        x1, y1 = min(x + w, self.width), min(y + h, self.height)
        x, y = max(x, 0), max(y, 0)
        if x1 <= x:
            return
        row = bytes(color) * (x1 - x)
        for line in range(y, y1):
            start = (line * self.width + x) * 3
            self.data[start : start + len(row)] = row

    def text(self, x: int, y: int, text: str, color: RGB = INK, scale: int = 1) -> None:
        for char in text:
            if char != " ":
                for gy, row in enumerate(font.glyph(char)):
                    for gx, mark in enumerate(row):
                        if mark == "#":
                            self.fill(x + gx * scale, y + gy * scale, scale, scale, color)
            x += (font.CELL_W + 1) * scale

    def blit(self, x: int, y: int, pixels: list[list[RGB]], scale: int) -> None:
        for line, row in enumerate(pixels):
            scaled = b"".join(bytes(color) * scale for color in row)
            for copy in range(scale):
                start = ((y + line * scale + copy) * self.width + x) * 3
                self.data[start : start + len(scaled)] = scaled

    def png(self) -> bytes:
        stride = self.width * 3
        raw = b"".join(
            b"\x00" + self.data[y * stride : (y + 1) * stride] for y in range(self.height)
        )

        def chunk(kind: bytes, body: bytes) -> bytes:
            crc = zlib.crc32(kind + body)
            return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", crc)

        header = struct.pack(">IIBBBBB", self.width, self.height, 8, 2, 0, 0, 0)
        return (
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(raw, 6))
            + chunk(b"IEND", b"")
        )


@dataclass(frozen=True)
class Cell:
    """One picture in the preview: a frame, plus the neighbours to ghost behind it."""

    frame: bytes
    label: str = ""
    previous: bytes | None = None
    following: bytes | None = None


def _blend(under: RGB, over: Sequence[int], alpha: int) -> RGB:
    r, g, b = (
        (o * alpha + u * (255 - alpha) + 127) // 255 for u, o in zip(under, over, strict=True)
    )
    return r, g, b


def _pixels(cell: Cell, width: int, rect: Rect, background: RGB | None) -> list[list[RGB]]:
    """The region of a cell as opaque colors: background, then ghosts, then the frame."""
    x0, y0, w, h = rect
    ghosts = ((cell.previous, ONION_PREVIOUS), (cell.following, ONION_NEXT))
    out = []
    for y in range(y0, y0 + h):
        row = []
        for x in range(x0, x0 + w):
            i = (y * width + x) * 4
            color = background or CHECKER[(x // CHECKER_CELL + y // CHECKER_CELL) % 2]
            for ghost, tint in ghosts:
                if ghost is not None and ghost[i + 3]:
                    color = _blend(color, tint, ONION_ALPHA * ghost[i + 3] // 255)
            if cell.frame[i + 3]:
                color = _blend(color, cell.frame[i : i + 3], cell.frame[i + 3])
            row.append(color)
        out.append(row)
    return out


def _flatten(frame: bytes) -> bytes:
    """Every painted pixel in one flat color, to judge the shape alone."""
    flat = bytearray(frame)
    for i in range(0, len(flat), 4):
        if flat[i + 3]:
            flat[i : i + 4] = (*SILHOUETTE, 255)
    return bytes(flat)


def _text_width(text: str, scale: int) -> int:
    return max(len(text) * (font.CELL_W + 1) - 1, 0) * scale


def _ruler_step(scale: int) -> int:
    """Source pixels between coordinate labels, so that three digits never overlap."""
    return next(step for step in (1, 2, 4, 8, 16, 32) if step * scale >= 20)


@dataclass(frozen=True)
class _Layout:
    cell_w: int
    cell_h: int
    columns: int
    ruler_left: int
    ruler_top: int
    label_h: int
    gap: int

    def size(self, count: int) -> tuple[int, int]:
        columns = min(self.columns, count)
        rows = -(-count // columns)
        return (
            columns * self.cell_w + (columns + 1) * self.gap,
            rows * self.cell_h + (rows + 1) * self.gap,
        )


def _layout(
    cells: Sequence[Cell], w: int, h: int, scale: int, grid: bool, columns: int | None
) -> _Layout:
    labelled = any(cell.label for cell in cells)
    ruler_left = _text_width(str(MAX_SIZE), 1) + 3 if grid else 0
    ruler_top = font.CELL_H + 2 if grid else 0
    label_h = font.CELL_H * LABEL_SCALE + 2 if labelled else 0
    gap = GAP if len(cells) > 1 else 0
    longest = max(_text_width(cell.label, LABEL_SCALE) for cell in cells)
    cell_w = max(ruler_left + w * scale, longest)
    cell_h = label_h + ruler_top + h * scale
    if columns is None:
        columns = max(1, (AUTO_SIZE - gap) // (cell_w + gap))
    return _Layout(cell_w, cell_h, columns, ruler_left, ruler_top, label_h, gap)


def render(
    cells: Sequence[Cell],
    width: int,
    height: int,
    *,
    scale: int | None = None,
    rect: Rect | None = None,
    background: RGB | None = None,
    grid: bool = False,
    tiled: bool = False,
    columns: int | None = None,
    silhouette: bool = False,
) -> bytes:
    """Lay the cells out left to right and top to bottom, and return a PNG.

    `width` and `height` are the sprite's; `rect` limits the picture to a region of it.
    A `scale` of None picks the largest useful one that keeps the image within AUTO_SIZE.
    """
    if not cells:
        raise ValueError("nothing to preview")
    if silhouette:
        cells = [replace(cell, frame=_flatten(cell.frame)) for cell in cells]
        background = background or SILHOUETTE_BACKGROUND
    if scale is not None and scale < 1:
        raise ValueError("scale must be at least 1")
    if columns is not None and columns < 1:
        raise ValueError("columns must be at least 1")
    x0, y0, w, h = rect or (0, 0, width, height)
    repeat = 3 if tiled else 1
    min_scale = 4 if grid else 1
    if grid and scale is not None and scale < min_scale:
        raise ValueError("grid needs a scale of at least 4")

    def fits(candidate: int, limit: int) -> bool:
        layout = _layout(cells, w * repeat, h * repeat, candidate, grid, columns)
        return max(layout.size(len(cells))) <= limit

    if scale is None:
        close_up = grid or (w, h) != (width, height)
        largest = CLOSE_UP_SCALE if close_up else MAX_SCALE
        scale = next((s for s in range(largest, min_scale, -1) if fits(s, AUTO_SIZE)), min_scale)
    if not fits(scale, MAX_SIZE):
        raise ValueError(
            f"the preview would be larger than {MAX_SIZE} pixels; "
            "lower scale, or narrow it with rect, frame or tag"
        )

    layout = _layout(cells, w * repeat, h * repeat, scale, grid, columns)
    canvas = Canvas(*layout.size(len(cells)), SURROUND)
    per_row = min(layout.columns, len(cells))
    for n, cell in enumerate(cells):
        left = layout.gap + n % per_row * (layout.cell_w + layout.gap)
        top = layout.gap + n // per_row * (layout.cell_h + layout.gap)
        canvas.text(left, top, cell.label, scale=LABEL_SCALE)
        art_x = left + layout.ruler_left
        art_y = top + layout.label_h + layout.ruler_top
        pixels = _pixels(cell, width, (x0, y0, w, h), background)
        if tiled:
            pixels = [row * repeat for row in pixels] * repeat
        canvas.blit(art_x, art_y, pixels, scale)
        if grid:
            _draw_grid(canvas, art_x, art_y, (x0, y0, w, h), repeat, scale)
    return canvas.png()


def _draw_grid(canvas: Canvas, art_x: int, art_y: int, rect: Rect, repeat: int, scale: int) -> None:
    """Pixel lines, a highlight every 8 pixels, and coordinates."""
    x0, y0, w, h = rect
    step = _ruler_step(scale)
    faint, strong = (96, 96, 104), (214, 180, 80)
    right, bottom = art_x + w * repeat * scale, art_y + h * repeat * scale
    # Coordinates are in sprite pixels, and restart in each repeat of a tiled preview.
    columns = [(i, x0 + i % w) for i in range(w * repeat)]
    rows = [(i, y0 + i % h) for i in range(h * repeat)]
    for i, x in columns:
        color = strong if x % 8 == 0 else faint
        canvas.fill(art_x + i * scale, art_y, 1, bottom - art_y, color)
        if x % step == 0:
            canvas.text(art_x + i * scale, art_y - font.CELL_H - 1, str(x))
    for i, y in rows:
        color = strong if y % 8 == 0 else faint
        canvas.fill(art_x, art_y + i * scale, right - art_x, 1, color)
        if y % step == 0:
            label = str(y)
            canvas.text(art_x - _text_width(label, 1) - 3, art_y + i * scale, label)
