# Items, icons, cards and board games

## Sets come first
Most games need many assets that belong together. Before drawing the second one, fix and
write down: canvas size, palette, outline color, light direction, padding and viewing
angle. Draw one or two, preview them side by side, then make the rest.

## Items and icons
- One object per canvas, filling most of it, with the same margin on every icon. A slight
  diagonal helps long things such as swords and wands.
- Each must be told apart by silhouette alone (`preview` silhouette=true). Color only
  supports it.
- At 16x16 show one idea; drop details that do not survive at 1x.
- Variants (rarity, element, team): draw once, then `palette_swap` into new files. Add a
  shape or mark as well, so color is not the only difference.

## Cards
- Build one template with fixed areas for cost, art, name and rules text, then keep those
  positions on every card. Leave the text areas plain: the game writes the text with a
  font, so names and numbers are not painted into the art.
- Draw art, frame and badges as separate files so the game can combine them. `draw` with
  `paste` and "src" copies a shared part into another sprite.
- Card text needs room. Check the planned size against the font before drawing: a 5x7
  font fits about 8 characters across a 48 px card.
- A card back must look the same upside down.

## Boards and pieces
- Decide the square or hex size first; pieces are smaller than it, with space around.
- Boards stay calm and low in contrast so the pieces stand out. Alternate squares differ
  clearly in value but not strongly.
- Players' pieces differ in shape or mark as well as color.
- Selection, legal move and last move markers are separate small sprites laid over the
  board, readable on both square colors.

## Numbers, resources and idle games
- Resource icons are read hundreds of times: simple, bright, clearly different.
- Give each upgrade tier a visible step (size, material, added parts), not only a new
  color.
- Progress bars and panels: see the tiles_ui guide for nine-slices. Digits come from a
  bitmap font (`create_font_sheet`, `export_bitmap_font`).
