"""Preview layout and pixel read-back, without Aseprite."""

from __future__ import annotations

import struct
import zlib

import pytest

from aseprite_mcp import render

CLEAR = (0, 0, 0, 0)
RED = (255, 0, 0, 255)
GREEN = (0, 255, 0, 255)


def frame(*pixels: tuple[int, int, int, int]) -> bytes:
    return bytes(channel for pixel in pixels for channel in pixel)


def decode(png: bytes) -> tuple[int, int, list[list[tuple[int, ...]]]]:
    """Width, height and rows of RGB tuples of a PNG written by `render`."""
    width, height = struct.unpack(">II", png[16:24])
    data, offset = b"", 8
    while offset < len(png):
        (length,) = struct.unpack(">I", png[offset : offset + 4])
        if png[offset + 4 : offset + 8] == b"IDAT":
            data += png[offset + 8 : offset + 8 + length]
        offset += 12 + length
    raw = zlib.decompress(data)
    stride = width * 3 + 1
    rows = [
        [tuple(raw[y * stride + 1 + x * 3 : y * stride + 4 + x * 3]) for x in range(width)]
        for y in range(height)
    ]
    return width, height, rows


def test_rows_use_palette_order_and_keep_alpha() -> None:
    pixels = frame(GREEN, CLEAR, RED, (0, 0, 255, 128))
    result = render.to_rows(pixels, 2, (0, 0, 2, 2), ["#ff0000", "#00ff00"])
    assert result == {
        "x": 0,
        "y": 0,
        "rows": ["b.", "ac"],
        "key": {"a": "#ff0000", "b": "#00ff00", "c": "#0000ff80"},
    }


def test_rows_of_a_region_keep_its_position() -> None:
    pixels = frame(CLEAR, CLEAR, CLEAR, RED)
    result = render.to_rows(pixels, 2, (1, 1, 1, 1), [])
    assert (result["x"], result["y"], result["rows"]) == (1, 1, ["a"])


def test_rows_refuse_what_cannot_be_written_as_text() -> None:
    with pytest.raises(ValueError, match="at most 128x128"):
        render.to_rows(bytes(200 * 100 * 4), 200, (0, 0, 200, 100), [])
    many = frame(*((n, 0, 0, 255) for n in range(len(render.KEY_CHARS) + 1)))
    with pytest.raises(ValueError, match="smaller rect"):
        render.to_rows(many, len(many) // 4, (0, 0, len(many) // 4, 1), [])


def test_single_frame_is_just_the_scaled_sprite() -> None:
    cell = render.Cell(frame(RED, CLEAR))
    width, height, rows = decode(render.render([cell], 2, 1, scale=3, background=(1, 2, 3)))
    assert (width, height) == (6, 3)
    assert rows[1] == [(255, 0, 0)] * 3 + [(1, 2, 3)] * 3


def test_automatic_scale_is_capped_and_fits_large_sprites() -> None:
    small = render.render([render.Cell(frame(RED))], 1, 1)
    assert decode(small)[:2] == (render.MAX_SCALE, render.MAX_SCALE)
    large = render.render([render.Cell(bytes(600 * 4))], 600, 1)
    assert decode(large)[0] == 1200


def test_frames_are_separated_by_a_gap() -> None:
    cells = [render.Cell(frame(RED)), render.Cell(frame(GREEN))]
    width, height, rows = decode(render.render(cells, 1, 1, scale=2))
    assert (width, height) == (render.GAP * 3 + 4, render.GAP * 2 + 2)
    line = rows[render.GAP]
    assert line[render.GAP] == (255, 0, 0)
    assert line[render.GAP + 2] == render.SURROUND
    assert line[render.GAP * 2 + 2] == (0, 255, 0)


def test_columns_wrap_frames_onto_new_rows() -> None:
    cells = [render.Cell(frame(RED))] * 3
    width, height, _ = decode(render.render(cells, 1, 1, scale=4, columns=2))
    assert (width, height) == (render.GAP * 3 + 8, render.GAP * 3 + 8)


def test_labels_add_height() -> None:
    plain = decode(render.render([render.Cell(frame(RED))], 1, 1, scale=8))
    labelled = decode(render.render([render.Cell(frame(RED), label="1")], 1, 1, scale=8))
    assert labelled[1] > plain[1]
    assert any(render.INK in row for row in labelled[2])


def test_onion_ghosts_neighbours_only_where_the_frame_is_empty() -> None:
    cell = render.Cell(
        frame(RED, CLEAR, CLEAR),
        previous=frame(GREEN, GREEN, CLEAR),
        following=frame(CLEAR, CLEAR, GREEN),
    )
    _, _, rows = decode(render.render([cell], 3, 1, scale=1, background=(0, 0, 0)))
    current, before, after = rows[0]
    assert current == (255, 0, 0)
    assert before[0] > before[2]  # tinted red
    assert after[2] > after[0]  # tinted blue


def test_tiled_repeats_the_frame_three_by_three() -> None:
    _, _, rows = decode(render.render([render.Cell(frame(RED, GREEN))], 2, 1, scale=1, tiled=True))
    assert len(rows) == 3
    assert rows[2] == [(255, 0, 0), (0, 255, 0)] * 3


def test_rect_shows_only_that_region() -> None:
    cell = render.Cell(frame(RED, GREEN))
    _, _, rows = decode(render.render([cell], 2, 1, scale=1, rect=(1, 0, 1, 1)))
    assert rows == [[(0, 255, 0)]]


def test_grid_adds_rulers_and_lines() -> None:
    width, height, rows = decode(render.render([render.Cell(bytes(16 * 4))], 4, 4, grid=True))
    assert width > 4 * render.MAX_SCALE and height > 4 * render.MAX_SCALE
    assert any(render.INK in row for row in rows)


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"scale": 0}, "at least 1"),
        ({"scale": 2, "grid": True}, "at least 4"),
        ({"columns": 0}, "columns"),
        ({"scale": 5000}, "larger than"),
    ],
)
def test_render_rejects_bad_options(kwargs: dict, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        render.render([render.Cell(frame(RED))], 1, 1, **kwargs)


def test_rect_and_color_validation() -> None:
    assert render.check_rect(None, 4, 3) == (0, 0, 4, 3)
    for bad in ([0, 0, 5, 1], [-1, 0, 1, 1], [0, 0, 0, 1], [0, 0, 1]):
        with pytest.raises(ValueError, match="rect"):
            render.check_rect(bad, 4, 3)
    assert render.parse_color("#0a141e") == (10, 20, 30)
    for bad in ("red", "#fff", "#gggggg"):
        with pytest.raises(ValueError, match="bad color"):
            render.parse_color(bad)


def test_measure_reports_bounds_and_spans_on_the_lowest_painted_row() -> None:
    planted = frame(CLEAR, RED, CLEAR, CLEAR, RED, CLEAR, RED, RED)  # 4x2
    lifted = frame(RED, CLEAR, CLEAR, CLEAR, CLEAR, CLEAR, CLEAR, CLEAR)
    row, (first, second, empty) = render.measure([planted, lifted, bytes(32)], 4, 2)
    assert row == 1
    assert first == {"bbox": [0, 0, 4, 2], "on_row": [[0, 0], [2, 3]]}
    assert second == {"bbox": [0, 0, 1, 1], "on_row": []}
    assert empty == {"bbox": None, "on_row": []}


def test_measure_a_chosen_row_and_empty_sprites() -> None:
    row, (found,) = render.measure([frame(RED, CLEAR, CLEAR, RED)], 2, 2, row=0)
    assert (row, found["on_row"]) == (0, [[0, 0]])
    assert render.measure([bytes(16)], 2, 2) == (None, [{"bbox": None, "on_row": []}])
    with pytest.raises(ValueError, match="rows 0-1"):
        render.measure([bytes(16)], 2, 2, row=2)


def test_silhouette_paints_every_pixel_one_color() -> None:
    cell = render.Cell(frame(RED, GREEN, CLEAR))
    _, _, rows = decode(render.render([cell], 3, 1, scale=1, silhouette=True))
    assert rows[0] == [render.SILHOUETTE] * 2 + [render.SILHOUETTE_BACKGROUND]
