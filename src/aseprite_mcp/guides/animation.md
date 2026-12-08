# Animation

## Principles that matter in pixel art
- Key poses first. Draw the extremes, check them, then add in-betweens.
- Anticipation: a small move the opposite way before a jump or attack.
- Squash and stretch by 1-2 pixels, keeping the apparent volume.
- Follow-through: hair, capes and tails lag a frame behind the body.
- Timing sells weight more than extra frames do. Hold poses, snap through fast motion.
- Move whole shapes consistently. Pixels that change at random between frames shimmer.

## Characters and creatures (frame count, duration per frame)
- idle: 2-4 frames, 150-300 ms. A 1 px breathing bob; feet do not move.
- walk: 4 frames, 100-150 ms (see below). 8 frames adds a "down" pose after each contact
  and an "up" pose after each passing.
- run: 4-8 frames, 60-100 ms. Lean forward; include a frame with both feet off the ground.
- jump: separate tags: takeoff (crouch), rise (stretched), fall, land (squashed).
- hover or float: 4 frames, 150 ms, the whole body up and down 1-2 px.
- blob or hop: squash, stretch, airborne, squash.
- attack: wind-up held 100-200 ms, strike 1-2 frames of 40-60 ms (a smear is fine),
  recovery 100-150 ms.
- hurt: 1-2 frames, 80-120 ms, pushed away from the hit.
- death: 4-8 frames, not looping, holding the last frame.

## Objects, effects and UI
- pickup or coin spin: 4-8 frames, 80-120 ms; the width shrinks and grows, the height
  stays.
- explosion or impact: 4-6 frames, 40-80 ms, not looping; biggest early, then breaks up.
- card flip: narrow to an edge, swap the face, widen. 4-6 frames, 40-60 ms.
- button or reward pulse: grow 1-2 px and settle, 2-4 frames, 60-100 ms.
- Plain movement (a piece sliding, a number rising) is better done in the game engine;
  animate frames only when the shape changes.

## Build in stages
Do not draw whole frames in one go: motion faults then hide under detail and cost a
redraw to fix. Finish and check each stage before starting the next.
1. Plan: write down, for every frame, where the contact points and main shapes are.
2. Give each part that moves on its own a layer, back to front. Each has its own outline,
   so layer order handles the overlaps.
3. Block in the moving shapes in flat colors. Preview and measure (see Check the motion).
4. Add the rest, then secondary motion, then shading and details. Parts must stay joined:
   a head or limb floating clear of the body in any frame is wrong.

## Walking
A planted foot must slide back the same distance every frame, or it skates in the game.
With a stride of S pixels the foot is at +S/2, 0, -S/2 from under the body, so it moves
S/2 per frame. Move the character at that speed in the game: 4 px per 130 ms is about
31 px/s. A 32 px tall figure suits a stride of about 8.

| Frame | 1 contact | 2 passing | 3 contact | 4 passing |
|---|---|---|---|---|
| Near leg | front | under, planted | back | lifted |
| Far leg | back | lifted | front | under, planted |
| Body | low | 1 px up | low | 1 px up |
| Near arm (opposes near leg) | back | hanging | forward | hanging |

- The knee bends forwards: on the lifted leg it points the way the character faces and
  the foot trails behind.
- At contact each hand should break the torso's silhouette by a pixel or two, otherwise
  the arm does not appear to swing. Keep limbs the same length in every frame.
- A far limb that shows in only one frame reads as a blinking pixel. Show it in a
  consistent way or hide it completely.
- With two steps in the cycle the body rises twice, so a trailing scarf or cape is up on
  the contacts and down on the passing frames.
- Four legs, top-down views and other bodies need their own plan, with the same rule:
  whatever touches the ground moves in equal steps.

## With these tools
- `add_frames` with copy_from, then change only what moves. `draw` with `shift` and a
  region moves one part; `paste` copies a part from another frame, optionally flipped.
- Reuse a pose by sending the same `rows` strings with another `key` or position, rather
  than typing it again.
- Set timing per frame range with `add_frames` count=0, duration_ms, duration_from and
  duration_to.
- `tag_animation` with repeat=1 for one-shot animations.
- `add_frames` only appends, so plan the frame order before building later tags.

## Check the motion
- Measure, do not estimate. `measure_frames` with the tag gives, for every frame, the
  size of the figure (`bbox`) and where it touches the ground row (`on_row`). Add `layer`
  to follow one part. Compare with your plan, including the step from the last frame back
  to the first.
- `preview` with tag and onion=true: red is the previous frame, blue the next. Ghosts show
  only where the current frame is transparent, so overlapped positions are invisible;
  use it for the overall swing, not for spacing.
- `preview` with `layer` shows one part alone: its size should stay constant.
- Feet on the ground stay on the same row; the body does not drift sideways unless meant.
- The last frame of a loop leads smoothly into the first.
- You see still frames, not playback. Say so when you report on an animation, and offer
  `export_gif` so the user can watch it.
