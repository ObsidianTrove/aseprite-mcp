# Color and palettes

## Use one palette for the whole game
- Pick it before drawing and pass it to `create_sprite`. A shared set of 16-32 colors is
  what makes separate assets look like one game.
- Reuse colors between materials rather than adding near-duplicates.

## Ramps
A ramp is one material's tones from dark to light, usually 3-5 colors.
- Change hue along the ramp, not only brightness: shadows drift towards blue or purple,
  highlights towards yellow or orange.
- Make steps clearly different in brightness. Two tones that look alike at 1x are wasted.
- Saturation is usually highest in the midtones, lower in the brightest highlights.

## Contrast
- Value (light and dark) carries the shape. It must read even without color.
- Give characters and interactive objects more contrast and saturation than backgrounds.
- Use the most saturated accent in only a few places, where the eye should go.
- Parts that touch or overlap need a clear step in value, not only in hue.
- Far-side limbs are darker than near ones, but still clearly lighter than the outline;
  a navy leg beside a near-black outline merges into it.

## Variants
- `palette_swap` maps exact colors, so swap a whole ramp at once, dark to dark and light
  to light.

## Indexed sprites
- In indexed color mode, a color that is not in the palette is replaced by the nearest
  entry without warning. Use palette hex values exactly, and confirm with `read_pixels`.
