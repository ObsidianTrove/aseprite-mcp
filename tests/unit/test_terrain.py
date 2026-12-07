import pytest

from aseprite_mcp import terrain


@pytest.mark.parametrize(("name", "count"), [("blob", 47), ("sides", 16)])
def test_layouts_are_complete_and_unique(name: str, count: int) -> None:
    layout = terrain.layout(name)
    assert len(layout.tiles) == len(set(layout.tiles)) == count
    assert count <= layout.columns * layout.rows


def test_corners_require_both_sides() -> None:
    for tile in terrain.layout("blob").tiles:
        for corner, sides in terrain.CORNERS.items():
            if corner in tile:
                assert tile.issuperset(sides)


def test_unknown_layout() -> None:
    with pytest.raises(ValueError, match="unknown terrain layout"):
        terrain.layout("hex")


def test_border_must_fit_tile() -> None:
    with pytest.raises(ValueError, match="border"):
        terrain.draw_ops("sides", 8, "#000000", "#ffffff", 5)
