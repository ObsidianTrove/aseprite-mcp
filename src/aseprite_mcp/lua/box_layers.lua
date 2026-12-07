-- Read the painted bounds, per frame, of every "box:<name>" layer (hitboxes and the like).
-- Params: path

local C = dofile(app.params.lib)

C.run(function(p)
  local s = C.open(p.path)
  local layers, boxes = {}, {}
  local function search(list)
    for _, l in ipairs(list) do
      if l.isGroup then
        search(l.layers)
      elseif l.isImage and l.name:sub(1, 4) == "box:" then
        local frames = {}
        for f = 1, #s.frames do
          local cel = l:cel(f)
          local box = false
          if cel and not cel.image:isEmpty() then
            local r = cel.image:shrinkBounds()
            box = { cel.position.x + r.x, cel.position.y + r.y, r.width, r.height }
          end
          frames[f] = box
        end
        layers[#layers + 1] = l.name
        boxes[l.name:sub(5)] = frames
      end
    end
  end
  search(s.layers)
  return { layers = layers, boxes = boxes }
end)
