-- Structural edits: frames, layers, tags, slices and canvas size.
-- Params: path, ops

local C = dofile(app.params.lib)

local function find_named(list, name, what)
  for _, item in ipairs(list) do
    if item.name == name then return item end
  end
  error(what .. " not found: " .. tostring(name))
end

local function image_layers(layers, out)
  for _, l in ipairs(layers) do
    if l.isGroup then
      image_layers(l.layers, out)
    else
      assert(not l.isTilemap, "move_frame does not support tilemap layers")
      out[#out + 1] = l
    end
  end
  return out
end

-- Aseprite's API cannot reorder frames, so move their contents instead.
local function move_frame(s, from, to)
  assert(s.frames[from] and s.frames[to], "move_frame: frames are 1-based and must exist")
  local layers = image_layers(s.layers, {})
  local order = {}
  for i = 1, #s.frames do order[i] = i end
  table.insert(order, to, table.remove(order, from))
  local saved = {}
  for i = 1, #s.frames do
    local frame = { duration = s.frames[i].duration, cels = {} }
    for n, layer in ipairs(layers) do
      local cel = layer:cel(i)
      if cel then frame.cels[n] = { image = cel.image:clone(), position = Point(cel.position) } end
    end
    saved[i] = frame
  end
  for i, old in ipairs(order) do
    s.frames[i].duration = saved[old].duration
    for n, layer in ipairs(layers) do
      local cel = layer:cel(i)
      if cel then s:deleteCel(cel) end
      local data = saved[old].cels[n]
      if data then s:newCel(layer, i, data.image, data.position) end
    end
  end
end

C.run(function(p)
  local s = C.open(p.path)
  for _, op in ipairs(p.ops) do
    local kind = op.op
    if kind == "delete_frames" then
      local frames = {}
      for _, f in ipairs(op.frames) do
        assert(s.frames[f], "delete_frames: frame " .. tostring(f) .. " does not exist")
        frames[#frames + 1] = f
      end
      assert(#frames < #s.frames, "delete_frames: a sprite needs at least one frame")
      table.sort(frames, function(a, b) return a > b end)
      for _, f in ipairs(frames) do s:deleteFrame(f) end
    elseif kind == "move_frame" then
      move_frame(s, op.frame, op.to)
    elseif kind == "delete_layer" then
      s:deleteLayer(C.find_layer(s, op.layer))
    elseif kind == "rename_layer" then
      C.find_layer(s, op.layer).name = op.name
    elseif kind == "set_layer" then
      local layer = C.find_layer(s, op.layer)
      if op.visible ~= nil then layer.isVisible = op.visible end
      if op.opacity then layer.opacity = op.opacity end
    elseif kind == "delete_tag" then
      s:deleteTag(find_named(s.tags, op.name, "tag"))
    elseif kind == "set_slice" then
      for _, old in ipairs(s.slices) do
        if old.name == op.name then
          s:deleteSlice(old)
          break
        end
      end
      local slice = s:newSlice(Rectangle(op.x, op.y, op.w, op.h))
      slice.name = op.name
      if op.center then
        slice.center = Rectangle(op.center[1], op.center[2], op.center[3], op.center[4])
      end
      if op.pivot then slice.pivot = Point(op.pivot[1], op.pivot[2]) end
    elseif kind == "delete_slice" then
      s:deleteSlice(find_named(s.slices, op.name, "slice"))
    elseif kind == "resize_canvas" then
      -- offset is where the old top-left corner lands on the new canvas
      s:crop(-(op.offset_x or 0), -(op.offset_y or 0), op.width, op.height)
    else
      error("unknown modify op: " .. tostring(kind))
    end
  end
  C.save(s)
  return C.info(s)
end)
