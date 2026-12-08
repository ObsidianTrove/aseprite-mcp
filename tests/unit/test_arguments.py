"""Unknown arguments and keys are reported, not dropped."""

from __future__ import annotations

import pytest

from aseprite_mcp import arguments as args


def test_unknown_names_are_listed_with_the_accepted_ones() -> None:
    args.check_names(["a"], ("a", "b"), "tool")
    with pytest.raises(ValueError, match=r"tool has no argument 'c', 'd'\. Accepted: a, b"):
        args.check_names(["a", "c", "d"], ("a", "b"), "tool", "argument")


def test_ops_are_checked_by_kind() -> None:
    args.check_ops(
        [{"op": "rect", "x": 0, "fill": True}, {"op": "nonsense", "z": 1}], args.DRAW_OPS
    )
    with pytest.raises(ValueError, match=r"ops\[1\] \(rect\) has no key 'filled'"):
        args.check_ops([{"op": "clear"}, {"op": "rect", "filled": True}], args.DRAW_OPS)


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("draw", {"frame": 2, "frames": [1]}),
        ("add_frames", {"duration_from": 2}),
        ("export_spritesheet", {"columns": 2}),
        ("export_spritesheet", {"columns": 2, "sheet_type": "vertical"}),
    ],
)
def test_arguments_that_would_have_no_effect_are_refused(tool: str, arguments: dict) -> None:
    with pytest.raises(ValueError):
        args.check_call(tool, arguments)


def test_useful_combinations_pass() -> None:
    args.check_call("draw", {"frames": [1, 2], "layer": None})
    args.check_call("add_frames", {"duration_ms": 100, "duration_from": 2})
    args.check_call("export_spritesheet", {"columns": 2, "sheet_type": "rows"})
