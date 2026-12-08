-- Render every frame to raw RGBA bytes, written one after another to `out_raw`.
-- Params: path, out_raw, layer?
-- Without `layer` the visible layers are flattened; with it, that layer's own pixels are
-- read, ignoring its visibility and opacity.

local C = dofile(app.params.lib)

C.run(function(p)
  local s = C.open(p.path)
  local layer
  if p.layer then
    layer = C.find_layer(s, p.layer)
    assert(not layer.isGroup, "cannot read a group layer; name one of the layers inside it")
    assert(not layer.isTilemap, "reading tilemap layers is not supported")
  end

  local out = assert(io.open(p.out_raw, "wb"), "cannot write " .. p.out_raw)
  local img = Image(s.width, s.height, ColorMode.RGB)
  for i = 1, #s.frames do
    img:clear()
    if layer then
      local cel = layer:cel(i)
      if cel then img:drawImage(cel.image, cel.position) end
    else
      img:drawSprite(s, i)
    end
    out:write(img.bytes)
  end
  out:close()

  local info = C.info(s)
  for i, t in ipairs(s.tags) do info.tags[i].repeats = t.repeats end
  return info
end)
