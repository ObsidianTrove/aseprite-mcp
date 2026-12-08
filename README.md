# aseprite-mcp

[![CI](https://github.com/ObsidianTrove/aseprite-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/ObsidianTrove/aseprite-mcp/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)

An [MCP](https://modelcontextprotocol.io) server that lets AI agents create **placeholder**
pixel-art game assets in [Aseprite](https://www.aseprite.org) and export them straight into
[Godot 4](https://godotengine.org) projects.

Sprites, animations, autotiling tilesets, UI panels, fonts, sounds and palette variants,
driven from any MCP-capable client: Claude Code, OpenAI Codex, Google Antigravity, LM Studio with local
models, and others.

> [!IMPORTANT]
> This project is for placeholder art: quick, iterable assets to build and test a game
> with while final art is made. Everything it writes is marked as an AI-generated
> placeholder, final art replaces each file in place without refactoring, and a release
> audit confirms that no placeholder ships. See [Placeholder assets](#placeholder-assets).

![Three slime variants with an idle animation, built entirely through MCP tool calls](docs/images/showcase.gif)

*Built entirely through MCP tool calls by [examples/showcase.py](examples/showcase.py).*

## Features

- **Placeholder tracking**: every sprite and export is marked as AI-generated, final art is
  never modified, and an audit command lists what still needs replacing before release
- **Pixel-level drawing** with an ASCII grid op that language models handle reliably, plus
  shapes, flood fill, outline, flip, rotate, shift and copy between sprites
- **Animation**: duplicate frames, set per-frame timing, tag named animations with
  forward / reverse / ping-pong playback and one-shot or looping behaviour
- **Editing**: delete and reorder frames, manage layers and tags, resize the canvas, and
  define hitboxes and pivots as Aseprite slices
- **Palettes**: apply hex palettes or palette files (e.g. from Lospec), convert to indexed
  color, and generate recolored variants
- **Placeholder text and audio**: a built-in pixel font covering printable ASCII, and
  synthesised sound effects and music loops, with no assets to source first
- **Image import**: bring in concept art or generated images, downscale with nearest-neighbor
  sampling and quantize to a palette
- **Visual feedback**: `preview` renders labelled frames with onion skinning, a coordinate
  grid, silhouettes, tiled repeats and close-ups; `measure_frames` compares positions
  across frames and `read_pixels` returns exact pixels as text, so models can find and
  correct their own mistakes. `export_gif` lets you watch the result move
- **Art guidance**: `art_guide` gives the agent concise advice on shading, color, animation,
  tiles, UI, icon sets, cards and board games, with a staged workflow and review checks
- **Godot 4 export**: `SpriteFrames` with timing and hitboxes preserved, extruded `TileSet`
  resources with collision shapes and autotile terrains, nine-slice `StyleBoxTexture`
  panels and bitmap fonts, ready to drop into a scene
- **Safe by default**: file access is limited to configured folders, and arbitrary Lua
  execution is disabled unless explicitly enabled

## How it works

```mermaid
flowchart LR
    A["MCP client<br/>(Claude Code, Codex,<br/>Antigravity, LM Studio)"] -- "stdio" --> B["aseprite-mcp<br/>(Python)"]
    B -- "aseprite -b --script tool.lua" --> C["Aseprite<br/>(headless)"]
    C --> D[".aseprite sources"]
    B --> E["Godot project<br/>PNG + .tres"]
```

Each tool call runs a separate headless Aseprite process (`aseprite -b`) with a bundled Lua
script. Arguments and results travel as JSON. Because nothing runs inside the editor, the
server never interferes with an Aseprite window you have open; use **File > Revert** to
reload a file after an agent has changed it.

## Requirements

- [Aseprite](https://www.aseprite.org) 1.3 or newer (Steam or standalone)
- [uv](https://docs.astral.sh/uv/), which also installs a suitable Python (3.11+)
- Any MCP client

## Installation

```sh
git clone https://github.com/ObsidianTrove/aseprite-mcp.git
cd aseprite-mcp
uv sync
```

Check that everything works against your Aseprite installation:

```sh
uv run pytest
```

## Configuration

The server is configured through environment variables, set in your MCP client's server
entry.

| Variable | Default | Purpose |
|---|---|---|
| `ASEPRITE_PATH` | auto-detected | Path to the Aseprite executable. Standard Steam and standalone locations on Windows, macOS and Linux are checked, then `PATH`. |
| `ASEPRITE_MCP_ROOTS` | your home folder | Folders the server may read and write, separated by `;` on Windows and `:` elsewhere. Point this at your game projects. |
| `ASEPRITE_MCP_ALLOW_LUA` | disabled | Set to `1` to enable the `run_lua` tool. |
| `ASEPRITE_TIMEOUT` | `120` | Seconds before a single Aseprite invocation is aborted. |

## Connecting a client

Every client launches the same command:

```sh
uv run --directory /absolute/path/to/aseprite-mcp aseprite-mcp
```

> [!TIP]
> Desktop apps may not see `uv` on their `PATH`, especially if it was installed after the
> app was opened. Restart the app, or use the absolute path to `uv`
> (`where uv` on Windows, `which uv` elsewhere) as the command.

### Claude Code

```sh
claude mcp add aseprite --scope user \
  -e ASEPRITE_MCP_ROOTS=/path/to/game/projects \
  -- uv run --directory /absolute/path/to/aseprite-mcp aseprite-mcp
```

Verify with `claude mcp get aseprite`, or `/mcp` inside a session.

### OpenAI Codex

Add the contents of [examples/clients/codex.toml](examples/clients/codex.toml) to
`~/.codex/config.toml`. This applies to both the CLI and the IDE extension. Verify with
`codex mcp list`.

### Google Antigravity

In the Agent panel, open **… > MCP Servers > Manage MCP Servers > View raw config** and merge
in [examples/clients/mcp.json](examples/clients/mcp.json). The file lives at
`~/.gemini/config/mcp_config.json` (older versions use `~/.gemini/antigravity/mcp_config.json`).

### LM Studio

Open **Program > Install > Edit mcp.json** (`~/.lmstudio/mcp.json`), merge in
[examples/clients/mcp.json](examples/clients/mcp.json), then enable the `mcp/aseprite`
integration in the chat sidebar.

### Other clients

Cursor, Cline, Continue, Claude Desktop and most other clients accept the same
`mcpServers` JSON shown in [examples/clients/mcp.json](examples/clients/mcp.json).

### Tool approval

Tools carry standard MCP annotations: `sprite_info`, `preview`, `read_pixels`, `measure_frames`,
`art_guide` and `placeholder_report` are read-only; every other tool writes files. Clients use these hints when deciding what to run without asking. The
Codex example auto-approves the read-only tools; in Claude Code you can allow
`mcp__aseprite__*` in your permission settings for unattended runs.

## Tools

| Tool | Description |
|---|---|
| `create_sprite` | Create an `.aseprite` file with size, frame count, color mode, palette and optional background. |
| `sprite_info` | Size, color mode, frames and durations, layers, tags and palette. |
| `add_layer` | Add a layer or layer group, optionally inside a group. |
| `add_frames` | Append empty or copied frames and set frame durations. Existing tags are preserved. |
| `tag_animation` | Name a frame range as an animation with a playback direction and repeat count. |
| `draw` | Apply drawing ops (`rows`, `pixels`, `rect`, `line`, `circle`, `ellipse`, `polygon`, `fill`, `outline`, `flip`, `rotate`, `shift`, `paste`, `clear`) to one or more frames. |
| `modify_sprite` | Delete or move frames; delete, rename or hide layers; delete tags; set slices (hitboxes); resize the canvas. |
| `create_terrain_tiles` | Create a placeholder autotile sheet (47-tile blob or 16-tile sides layout). |
| `set_palette` | Set the palette from hex colors or a palette file; optionally convert to indexed color. |
| `palette_swap` | Recolor exact colors across all layers and frames, in place or into a new file. |
| `import_image` | Import a PNG/JPG/GIF, resize with nearest-neighbor sampling and reduce colors. |
| `preview` | Render frames or a tagged animation as a PNG, with optional onion skin, silhouette, coordinate grid, 3×3 tiling, crop and background color. |
| `read_pixels` | Read a frame, layer or region as a text grid in the same format `draw` accepts. |
| `measure_frames` | Each frame's bounding box and its painted spans on the ground row (or any row), to check foot placement and consistency. |
| `art_guide` | Practical advice on shading, color, animation, tiles, UI and game pieces, loaded by topic. |
| `export_spritesheet` | Export a sprite sheet PNG with optional Aseprite JSON metadata. |
| `export_gif` | Export an animation as a GIF to watch it play. |
| `export_godot_spriteframes` | Export PNG + `SpriteFrames` `.tres` into a Godot project. |
| `create_font_sheet` | Create a placeholder font sheet with all printable ASCII characters. |
| `create_sound` | Synthesise a placeholder sound effect or music loop as WAV, from a preset or a list of tones. |
| `export_tileset` | Export an extruded tileset PNG, optionally with a Godot `TileSet` `.tres` including collision and terrains. |
| `export_stylebox` | Export a nine-slice UI panel as PNG + `StyleBoxTexture` `.tres`. |
| `export_bitmap_font` | Export a glyph grid as a bitmap font (PNG + `.fnt`). |
| `batch_export` | Re-export every `.aseprite` file in a folder tree, each the way it was last exported. |
| `placeholder_report` | List every placeholder asset under a folder, with the sizes and animation names its replacement must match. |
| `run_lua` | Run arbitrary Aseprite Lua. Disabled by default. |

Conventions: paths are absolute; frames are 1-based, matching the Aseprite UI; colors are
`#rrggbb` or `#rrggbbaa`. Unknown arguments and operation keys are rejected with the list
of accepted ones, so a model's mistake is never silently ignored.

The `rows` drawing op describes pixel art as text, one character per pixel:

```json
{
  "op": "rows", "x": 4, "y": 2,
  "rows": ["..kk..",
           ".kggk.",
           "kggggk"],
  "key": { "k": "#1a1c2c", "g": "#38b764" }
}
```

## Example prompts

> Create a 16×16 placeholder knight using the Sweetie 16 palette in
> `C:\Games\Quest\art\placeholder\characters\knight.aseprite`. Add a four-frame walk cycle
> tagged `walk`, preview it, and fix anything that looks off.

> Make a set of twelve 16×16 resource icons for an incremental game under
> `C:\Games\Mine\art\placeholder\icons`, then a card frame and card back for a deck
> builder, all on one palette.

> Make red and blue variants of `C:\Games\Quest\art\placeholder\enemies\slime.aseprite`
> with `palette_swap`, then export all three to my Godot project at `C:\Games\Quest` as
> SpriteFrames.

> Slice `C:\Games\Quest\art\placeholder\tiles\terrain.aseprite` into 16×16 tiles with 1 px
> extrusion and create a Godot TileSet in `C:\Games\Quest\assets\tiles`.

> Which assets in `C:\Games\Quest` are still placeholders, and what does the artist need to
> match for each one?

## Placeholder assets

The server is built for placeholder art, and it keeps placeholders identifiable from the
moment they are created until they are replaced:

- **Everything it writes is marked.** `.aseprite` files carry a sprite property, PNGs a
  metadata chunk, Godot resources `metadata/placeholder = true`, and sprite sheet JSON a
  `placeholder` flag. The marker lives inside each file, so replacing the file removes it.
- **Final art is never touched.** Unmarked files count as final: the server will not modify
  them, and placeholder exports will not overwrite them.
- **Final art drops in place.** Placeholder and final sources live in parallel folders and
  export to the same `res://` paths, so scenes and code need no changes when art is swapped.
- **Releases are checked.** `aseprite-mcp-audit` lists every remaining placeholder and exits
  non-zero while any are left, for use before submitting to Steam, the App Store or Google
  Play, and in CI.

```
my-game/
  art/placeholder/enemies/slime.aseprite   AI-generated source (marked)
  art/final/enemies/slime.aseprite         hand-made source, same relative path
  assets/sprites/enemies/slime.png/.tres   one export; scenes reference only this
  store/                                   storefront art, audited before release
```

```sh
uv run aseprite-mcp-audit /path/to/my-game/assets /path/to/my-game/store
```

[docs/placeholder-workflow.md](docs/placeholder-workflow.md) covers the markers, the
replacement contract (names, animation tags, frame and tile sizes), swapping in final art,
CI setup and a storefront checklist. [examples/game-layout](examples/game-layout) is a
folder skeleton to copy into a new Godot project.

## Re-exporting

When a source lives under `art/placeholder/` or `art/final/` in the Godot project, each
export is recorded in `art/exports.json`. `batch_export` replays those records, so a
tileset is rebuilt as a tileset with the same collision and terrains, and final art saved
at the mirrored path lands exactly where its placeholder did. Commit the file with the
game. Sources without a record are exported as `SpriteFrames`.

## Using the assets in Godot

1. Export with `export_godot_spriteframes` (or `batch_export` for a whole folder).
2. Add an `AnimatedSprite2D` node, set **Sprite Frames** to the generated `.tres`, and play
   an animation by its Aseprite tag name.
3. For tilesets, use `export_tileset` with `godot_project` and assign the generated `.tres` to
   a `TileMapLayer`. The atlas margins and separation already account for the extrusion.
   Collision is on physics layer 0 and terrains are in terrain set 0, so
   `set_cells_terrain_connect` autotiles. Re-exporting rewrites the `.tres`: define
   collision and terrains in the tool call, not by editing the file.
4. For UI, use an `export_stylebox` resource as a theme style (for example the `panel`
   style of a `PanelContainer`). Load a `.fnt` like any font, at its glyph height.
5. Slices arrive as `sprite_frames.get_meta("slices")`, a dictionary of `Rect2` measured
   from the frame's top-left corner (subtract half the frame size under a centred
   `AnimatedSprite2D`). Pivots are in `pivots`.
6. For boxes that change per frame, paint them on a layer named `box:<name>` (or key an
   Aseprite slice on several frames). These layers never appear in the exported image.
   They arrive as `get_meta("boxes")[name][animation][frame]`, an empty `Rect2` where
   there is no box.
7. Sounds are plain `.wav` files; loops made with `loop=True` are detected on import.
8. Placeholder resources carry `metadata/placeholder = true`; check it in code with
   `resource.get_meta("placeholder", false)`, for example to flag placeholders in debug
   builds.

Recommended project settings for crisp pixel art on desktop and mobile:

| Setting | Value |
|---|---|
| Rendering > Textures > Default Texture Filter | Nearest |
| Display > Window > Stretch > Mode | `viewport` |
| Display > Window > Stretch > Scale Mode | `integer` |
| Base resolution | e.g. 320×180 or 480×270, which scale cleanly to common displays |

Keep exports at scale 1 and let the viewport do the scaling.

## Security model

- Every path must be absolute and inside a folder listed in `ASEPRITE_MCP_ROOTS`; relative
  paths and `..` traversal outside a root are rejected.
- Godot exports are confined to the given project folder.
- Files without the placeholder marker are treated as final art and are never modified or
  overwritten. See [Placeholder assets](#placeholder-assets).
- `run_lua` can execute arbitrary code with your user's permissions, bypasses placeholder
  marking, and is off unless `ASEPRITE_MCP_ALLOW_LUA=1` is set.
- The server makes no network requests.

## Local models

Tool-calling quality matters more than model size, but very small models struggle with
multi-step workflows. Models from roughly 14B parameters up with dependable tool calling work
well. Give the model at least 16k tokens of context; the tool definitions alone use a few
thousand.

For speed, make sure the model and its context fit entirely in GPU memory. In LM Studio,
an oversized context length or several parallel slots can push the KV cache into system
memory and cut throughput by an order of magnitude; a 32k context, a single slot, flash
attention and a quantized KV cache are good starting points.

## Development

```sh
uv sync                         # install runtime and dev dependencies
uv run pytest                   # unit + integration tests
uv run pytest tests/unit        # tests that need no Aseprite installation
uv run ruff check .             # lint
uv run ruff format .            # format
uv run aseprite-mcp-audit PATH  # list placeholder assets; exit 1 if any
```

Integration tests start the server as a subprocess and exercise every tool over the MCP
protocol against a real Aseprite installation, checking pixel values, image dimensions,
generated Godot resources and error messages. They are skipped automatically when Aseprite
is not found, which is the case in CI.

A further set loads the exports in a real Godot engine and checks collision, autotiling,
animation timing, UI margins, fonts and slices. Set `GODOT_PATH` to a Godot 4 executable
(on Windows, the `_console.exe` build) to run them.

### Project layout

```
src/aseprite_mcp/
  server.py       MCP tool definitions
  aseprite.py     Aseprite CLI and Lua bridge
  godot.py        Godot .tres and .fnt generation
  render.py       preview images and pixel read-back
  guides/         the text served by art_guide
  terrain.py      autotile layouts
  font.py         built-in placeholder pixel font
  audio.py        placeholder sound synthesis
  recipes.py      recorded exports for batch_export
  placeholder.py  placeholder markers, final-art guards and the audit
  paths.py        path validation
  config.py       environment configuration
  lua/            Aseprite scripts, plus shared helpers in common.lua
tests/
  unit/           pure-Python tests
  integration/    end-to-end tests over MCP stdio
examples/
  clients/        client configuration
  game-layout/    folder skeleton for a game project using placeholder art
  showcase.py     scripted showcase
docs/
  placeholder-workflow.md   marking, replacing and auditing placeholder assets
```

### Adding a tool

1. Add `src/aseprite_mcp/lua/<tool>.lua` following the pattern in `sprite_info.lua`: call
   `C.run(function(p) ... end)` and return a table. Save sprites with `C.save`, which
   applies the placeholder marker.
2. Add a function decorated with `@tool()` in `server.py` that validates paths and calls
   `aseprite.lua("<tool>", ...)`. Use `_in` for files the tool reads, `_edit` for sprites it
   modifies, `_new` for sprites it creates, and `_out` plus `placeholder.guard_export` and
   `placeholder.mark` for exports. Its docstring becomes the description the model sees.
3. Add an integration test in `tests/integration/test_tools.py`.

The Aseprite scripting API is documented at <https://aseprite.org/api>.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `Aseprite executable not found` | Set `ASEPRITE_PATH` to the full path of the executable. |
| `... is outside the allowed folders` | Add the folder to `ASEPRITE_MCP_ROOTS` and restart the server. |
| Client cannot start the server | Use the absolute path to `uv` as the command; restart the client. |
| Changes do not appear in the open editor | Use **File > Revert** in Aseprite. |
| Tool calls time out on large batches | Increase `ASEPRITE_TIMEOUT` and the client's tool timeout. |
| `... is final art ...` | The file has no placeholder marker, so the server will not change it. Write a new placeholder (e.g. `palette_swap` with `out_path`), or see [Limitations](docs/placeholder-workflow.md#limitations) for files made before marking existed. |

## License

[MIT](LICENSE)

## Acknowledgements

Aseprite is a trademark of Igara Studio S.A. Godot is a trademark of the Godot Foundation.
This project is not affiliated with or endorsed by either.
