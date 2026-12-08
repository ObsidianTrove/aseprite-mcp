-- Save frames as an animated GIF, in the order given.
-- Params: path, out_gif, order (frame numbers), scale
-- The command line's --tag ignores ping-pong directions, so the frames are laid out in
-- playback order in a temporary sprite. The source is not modified.

local C = dofile(app.params.lib)

C.run(function(p)
  local src = C.open(p.path)
  local width, height = src.width * p.scale, src.height * p.scale
  local out = Sprite(width, height, ColorMode.RGB)
  for i, n in ipairs(p.order) do
    if i > 1 then out:newEmptyFrame() end
    out.frames[i].duration = src.frames[n].duration
    local img = Image(src.width, src.height, ColorMode.RGB)
    img:clear()
    img:drawSprite(src, n)
    img:resize(width, height) -- nearest neighbour
    out:newCel(out.layers[1], i, img, Point(0, 0))
  end
  out:saveCopyAs(p.out_gif)
  return { frames = #out.frames }
end)
