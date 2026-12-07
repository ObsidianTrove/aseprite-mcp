"""Export recipes: remember how each source was exported so `batch_export` can repeat it.

A source under `<project>/art/placeholder/` or `<project>/art/final/` is identified by its
path below that folder, without the extension. Final art saved at the mirrored path
therefore finds the recipe its placeholder recorded, and a tileset is re-exported as a
tileset rather than as an animation. Recipes live in `<project>/art/exports.json`; commit
it with the game.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

MANIFEST = Path("art") / "exports.json"
SOURCE_FOLDERS = ("placeholder", "final")


def key(project: Path, src: Path) -> str | None:
    """The recipe key for `src`, or None if it is not in the project's source folders."""
    for folder in SOURCE_FOLDERS:
        base = (project / "art" / folder).resolve()
        if src.resolve().is_relative_to(base):
            return src.resolve().relative_to(base).with_suffix("").as_posix()
    return None


def project_of(src: Path) -> Path | None:
    """The Godot project whose `art/` source folders contain `src`, if any."""
    for parent in src.resolve().parents:
        if (parent / "project.godot").is_file():
            return parent if key(parent, src) else None
    return None


def load(project: Path) -> dict[str, dict[str, Any]]:
    path = project / MANIFEST
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def record(project: Path, src: Path, recipe: dict[str, Any]) -> None:
    """Store the recipe for `src`; `None` values are omitted. A no-op for other sources."""
    name = key(project, src)
    if name is None:
        return
    recipes = load(project)
    recipes[name] = {k: v for k, v in recipe.items() if v is not None}
    path = project / MANIFEST
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(recipes, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def lookup(project: Path, src: Path) -> dict[str, Any] | None:
    name = key(project, src)
    return load(project).get(name) if name else None
