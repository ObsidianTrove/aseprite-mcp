# Sprites: shape and shading

## Work in this order
1. Silhouette in one flat color. If the subject is not recognisable now, shading will not
   fix it. Exaggerate what identifies it: head, weapon, ears, tail.
2. Flat base colors for each material.
3. Shadows, then highlights, from one light direction (default: top-left). Keep that
   direction on every asset in the set.
4. Outline and small details.

Preview after each step, not only at the end.

## Size and readability
- Pick the size from the game's tile, board square or card size (16 or 32 are typical for
  tiles) and keep related assets in proportion to each other.
- Small sprites need big features: at 16x16, a head of 6-8 pixels and eyes of 1-2 pixels.
- Check at scale=1 or 2 as well as zoomed in. Players see it small.

## Clean lines
- Draw lines one pixel wide, without L-shaped corners ("doubles").
- In a curve, segment lengths should change steadily (4,3,2,1,1,2,3,4), never jump back
  and forth (3,1,3,2).
- Remove single stray pixels that belong to no shape, except deliberate eyes and glints.

## Shading
- Two or three tones per material are usually enough.
- Follow the form. Do not run bands parallel to the outline ("pillow shading").
- Anti-alias only inside the sprite, and only on long curves. The edge against
  transparency stays hard, because the background is unknown.
- Use dithering sparingly, on large areas; on small sprites it reads as noise.

## Outlines
- A dark outline separates a character from busy backgrounds.
- Prefer a very dark hue from the palette over pure black.
- Selective outline: lighten the outline where light hits, keep it dark underneath.

## Overlapping parts
- Where one part crosses another (arm over torso, leg over leg), give them clearly
  different light and dark values. An outline alone is not enough: a green sleeve on a
  green tunic reads as straps.
- Space is tight: a 2 px limb with its outline is 4 px wide. Simplify the pose before
  squeezing two outlined limbs into the same few pixels.
- Keep parts that cross or move on separate layers instead of merging them in one grid.

## Reviewing
Look in this order, and fix the earlier problems first:
1. At scale 1 or 2, and with `preview` silhouette=true: can you name every shape? A
   sleeve that could be a sash or a knee that could be a coat tail is wrong, however clean
   its pixels are.
2. Proportions and positions that should match between frames or between assets.
3. Stray pixels, including 1 px slivers of a lower layer showing between outlines.

## Fixing mistakes
- `preview` with grid=true shows pixel coordinates.
- `read_pixels` returns the exact pixels as a `rows` grid. Edit the strings and draw them
  back; to remove pixels, put {"op":"clear"} first, since '.' leaves a pixel unchanged.
- Change one part at a time and preview it before the next. Keep what already works;
  redrawing everything brings new faults.
- If a shape still does not read after two tries, change the design (a shorter sleeve, a
  simpler pose, another color) instead of moving more pixels.
- Say what still looks wrong when you finish.
