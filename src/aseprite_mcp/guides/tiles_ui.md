# Tiles, backgrounds and UI

## Seamless tiles
- The left edge must continue into the right, and the top into the bottom. Check with
  `preview` tiled=true, which shows the tile repeated 3x3.
- Avoid one strong feature per tile; it reads as a grid when repeated. Spread detail
  evenly and keep large areas calm.
- `draw` with `shift` and wrap=true moves the seams to the middle, where they are easier
  to fix. Shift back afterwards.
- Make 2-3 variants of common ground tiles that share the same edges.

## Autotiles
- `create_terrain_tiles` makes the layout. Paint detail over it without moving tiles, and
  keep each connecting edge identical between neighbours.

## Layering
- Backgrounds: lower contrast and saturation than the play area; farther layers lighter or
  bluer.
- Solid ground needs a clearly lit top edge so players can see where they can stand.

## UI panels and icons
- Nine-slice panels: corners hold the detail; edges and centre must stretch or tile
  cleanly. Mark the stretchable area with a slice that has a "center".
- Give icons the same outline, light direction and padding as each other.
- Button states: pressed moves the content down 1 px and drops the highlight; disabled
  loses saturation and contrast.
