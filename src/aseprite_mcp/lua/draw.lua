-- Apply a list of drawing operations to one layer on one or more frames.
-- Params: path, ops, layer?, frame? | frames?
--
-- Ops (coordinates in pixels, origin top-left):
--   {op="pixels", points={{x,y},...}, color="#rrggbb"}
--   {op="pixels", points={{x,y,"#rrggbb"},...}}
--   {op="rect", x=,y=,w=,h=, color=, fill=true|false}
--   {op="line", x1=,y1=,x2=,y2=, color=}
--   {op="circle", cx=,cy=,r=, color=, fill=true|false}
--   {op="rows", x=0, y=0, rows={"..aa..", ".abba."}, key={a="#000000", b="#ff0000"}}  ('.' or ' ' = skip)
--   {op="clear", color=optional}   (clear whole cel to transparent or a color)
--   {op="fill", x=,y=, color=}
--   {op="ellipse", x=,y=,w=,h=, color=, fill=}
--   {op="polygon", points={{x,y},...}, color=, fill=}
--   {op="outline", color=}
--   {op="flip", axis="horizontal"|"vertical", x?,y?,w?,h?}
--   {op="shift", dx=, dy=, wrap=, x?,y?,w?,h?}
--   {op="rotate", angle=90|180|270, x?,y?,w?,h?}
--   {op="paste", x=,y=, src?=path, src_frame?, src_layer?, rect?={x,y,w,h}, flip_x?, flip_y?}

local C = dofile(app.params.lib)

local function plot(img, x, y, v)
  if x >= 0 and y >= 0 and x < img.width and y < img.height then img:drawPixel(x, y, v) end
end

local function line(img, x1, y1, x2, y2, v)
  local dx, dy = math.abs(x2 - x1), -math.abs(y2 - y1)
  local sx = x1 < x2 and 1 or -1
  local sy = y1 < y2 and 1 or -1
  local err = dx + dy
  while true do
    plot(img, x1, y1, v)
    if x1 == x2 and y1 == y2 then break end
    local e2 = 2 * err
    if e2 >= dy then err = err + dy; x1 = x1 + sx end
    if e2 <= dx then err = err + dx; y1 = y1 + sy end
  end
end

local function circle(img, cx, cy, r, v, fill)
  for y = -r, r do
    for x = -r, r do
      local d = x * x + y * y
      if fill then
        if d <= r * r + r then plot(img, cx + x, cy + y, v) end
      else
        if d <= r * r + r and d >= r * r - r then plot(img, cx + x, cy + y, v) end
      end
    end
  end
end

local function transparent(s, v)
  if s.colorMode == ColorMode.INDEXED then return v == s.transparentColor end
  if s.colorMode == ColorMode.GRAY then return app.pixelColor.grayaA(v) == 0 end
  return app.pixelColor.rgbaA(v) == 0
end

local function blank(s)
  return s.colorMode == ColorMode.INDEXED and s.transparentColor or 0
end

local function flood(img, x, y, v)
  if x < 0 or y < 0 or x >= img.width or y >= img.height then return end
  local old = img:getPixel(x, y)
  if old == v then return end
  local stack = { { x, y } }
  while #stack > 0 do
    local pt = table.remove(stack)
    local px, py = pt[1], pt[2]
    if px >= 0 and py >= 0 and px < img.width and py < img.height
        and img:getPixel(px, py) == old then
      img:drawPixel(px, py, v)
      stack[#stack + 1] = { px + 1, py }
      stack[#stack + 1] = { px - 1, py }
      stack[#stack + 1] = { px, py + 1 }
      stack[#stack + 1] = { px, py - 1 }
    end
  end
end

local function ellipse(img, x, y, w, h, v, fill)
  local cx, cy, rx, ry = x + (w - 1) / 2, y + (h - 1) / 2, w / 2, h / 2
  local function inside(px, py)
    return ((px - cx) / rx) ^ 2 + ((py - cy) / ry) ^ 2 <= 1
  end
  for py = y, y + h - 1 do
    for px = x, x + w - 1 do
      if inside(px, py) and (fill or not (inside(px - 1, py) and inside(px + 1, py)
          and inside(px, py - 1) and inside(px, py + 1))) then
        plot(img, px, py, v)
      end
    end
  end
end

local function polygon(img, points, v, fill)
  assert(#points >= 3, "polygon needs at least 3 points")
  if fill then
    local top, bottom = math.huge, -math.huge
    for _, pt in ipairs(points) do
      top, bottom = math.min(top, pt[2]), math.max(bottom, pt[2])
    end
    for y = top, bottom do
      local xs = {}
      for i, a in ipairs(points) do
        local b = points[i % #points + 1]
        if (a[2] <= y and b[2] > y) or (b[2] <= y and a[2] > y) then
          xs[#xs + 1] = a[1] + (y - a[2]) * (b[1] - a[1]) / (b[2] - a[2])
        end
      end
      table.sort(xs)
      for i = 1, #xs - 1, 2 do
        for x = math.ceil(xs[i]), math.floor(xs[i + 1]) do plot(img, x, y, v) end
      end
    end
  end
  for i, a in ipairs(points) do
    local b = points[i % #points + 1]
    line(img, a[1], a[2], b[1], b[2], v)
  end
end

local function outline(s, img, v)
  local hits = {}
  local function solid(x, y)
    return x >= 0 and y >= 0 and x < img.width and y < img.height
      and not transparent(s, img:getPixel(x, y))
  end
  for y = 0, img.height - 1 do
    for x = 0, img.width - 1 do
      if not solid(x, y)
          and (solid(x - 1, y) or solid(x + 1, y) or solid(x, y - 1) or solid(x, y + 1)) then
        hits[#hits + 1] = { x, y }
      end
    end
  end
  for _, h in ipairs(hits) do img:drawPixel(h[1], h[2], v) end
end

-- flip, shift and rotate: move every pixel of a region to a new place inside it.
local function transform(s, img, op)
  local ox, oy = op.x or 0, op.y or 0
  local w, h = op.w or img.width - ox, op.h or img.height - oy
  assert(ox >= 0 and oy >= 0 and ox + w <= img.width and oy + h <= img.height,
    op.op .. ": region is outside the canvas")
  if op.op == "flip" then
    assert(op.axis == "horizontal" or op.axis == "vertical",
      "flip: axis must be horizontal or vertical")
  elseif op.op == "rotate" then
    assert(op.angle == 90 or op.angle == 180 or op.angle == 270,
      "rotate: angle must be 90, 180 or 270")
    assert(op.angle == 180 or w == h, "rotate: 90 and 270 need a square region")
  end
  local source = img:clone()
  for y = 0, h - 1 do
    for x = 0, w - 1 do img:drawPixel(ox + x, oy + y, blank(s)) end
  end
  for y = 0, h - 1 do
    for x = 0, w - 1 do
      local nx, ny
      if op.op == "flip" then
        if op.axis == "horizontal" then nx, ny = w - 1 - x, y else nx, ny = x, h - 1 - y end
      elseif op.op == "shift" then
        nx, ny = x + (op.dx or 0), y + (op.dy or 0)
        if op.wrap then nx, ny = nx % w, ny % h end
      elseif op.angle == 180 then
        nx, ny = w - 1 - x, h - 1 - y
      elseif op.angle == 90 then
        nx, ny = h - 1 - y, x
      else
        nx, ny = y, w - 1 - x
      end
      if nx >= 0 and ny >= 0 and nx < w and ny < h then
        img:drawPixel(ox + nx, oy + ny, source:getPixel(ox + x, oy + y))
      end
    end
  end
end

local function hex_of(src, v)
  local pc = app.pixelColor
  if src.colorMode == ColorMode.INDEXED then return C.hex(src.palettes[1]:getColor(v)) end
  if src.colorMode == ColorMode.GRAY then
    local g = pc.grayaV(v)
    return string.format("#%02x%02x%02x%02x", g, g, g, pc.grayaA(v))
  end
  return string.format("#%02x%02x%02x%02x", pc.rgbaR(v), pc.rgbaG(v), pc.rgbaB(v), pc.rgbaA(v))
end

-- Copy pixels from `src` (this sprite or another file) onto `img`, the cel being drawn.
local function paste(s, img, src, layer, fno, op)
  local frame_no = op.src_frame or fno
  local layer_name = op.src_layer or (src == s and layer.name or nil)
  local from
  if src == s and frame_no == fno and layer_name == layer.name then
    from = img:clone() -- includes the ops applied so far
  else
    assert(src.frames[frame_no], "paste: source frame " .. tostring(frame_no) .. " does not exist")
    from = Image(src.width, src.height, src.colorMode)
    from:clear()
    if layer_name then
      local cel = C.find_layer(src, layer_name):cel(frame_no)
      if cel then from:drawImage(cel.image, cel.position) end
    else
      from:drawSprite(src, frame_no)
    end
  end
  local r = op.rect or { 0, 0, src.width, src.height }
  local cache = {}
  for y = 0, r[4] - 1 do
    for x = 0, r[3] - 1 do
      local sx, sy = r[1] + x, r[2] + y
      if sx >= 0 and sy >= 0 and sx < from.width and sy < from.height then
        local v = from:getPixel(sx, sy)
        if not transparent(src, v) then
          if src ~= s then
            cache[v] = cache[v] or C.pixel(s, hex_of(src, v))
            v = cache[v]
          end
          local dx = op.flip_x and r[3] - 1 - x or x
          local dy = op.flip_y and r[4] - 1 - y or y
          plot(img, (op.x or 0) + dx, (op.y or 0) + dy, v)
        end
      end
    end
  end
end

C.run(function(p)
  local s = C.open(p.path)
  local layer = C.find_layer(s, p.layer)
  local frames = p.frames or { p.frame or 1 }
  local n = 0
  local sources = {}
  local function source(path)
    if not path then return s end
    if not sources[path] then
      sources[path] = C.open(path)
      app.sprite = s
    end
    return sources[path]
  end
  for _, fno in ipairs(frames) do
    local img, commit = C.canvas(s, layer, fno)
    for _, op in ipairs(p.ops) do
      local kind = op.op
      if kind == "pixels" then
        for _, pt in ipairs(op.points) do
          plot(img, pt[1], pt[2], C.pixel(s, pt[3] or op.color))
        end
      elseif kind == "rect" then
        local v = C.pixel(s, op.color)
        for y = op.y, op.y + op.h - 1 do
          for x = op.x, op.x + op.w - 1 do
            if op.fill or y == op.y or y == op.y + op.h - 1 or x == op.x or x == op.x + op.w - 1 then
              plot(img, x, y, v)
            end
          end
        end
      elseif kind == "line" then
        line(img, op.x1, op.y1, op.x2, op.y2, C.pixel(s, op.color))
      elseif kind == "circle" then
        circle(img, op.cx, op.cy, op.r, C.pixel(s, op.color), op.fill)
      elseif kind == "rows" then
        local cache = {}
        for k, c in pairs(op.key) do cache[k] = C.pixel(s, c) end
        local ox, oy = op.x or 0, op.y or 0
        for ry, row in ipairs(op.rows) do
          for rx = 1, #row do
            local ch = row:sub(rx, rx)
            if ch ~= "." and ch ~= " " then
              local v = cache[ch]
              assert(v ~= nil, "rows: character '" .. ch .. "' missing from key")
              plot(img, ox + rx - 1, oy + ry - 1, v)
            end
          end
        end
      elseif kind == "clear" then
        if op.color then img:clear(C.pixel(s, op.color)) else img:clear() end
      elseif kind == "fill" then
        flood(img, op.x, op.y, C.pixel(s, op.color))
      elseif kind == "ellipse" then
        ellipse(img, op.x, op.y, op.w, op.h, C.pixel(s, op.color), op.fill)
      elseif kind == "polygon" then
        polygon(img, op.points, C.pixel(s, op.color), op.fill)
      elseif kind == "outline" then
        outline(s, img, C.pixel(s, op.color))
      elseif kind == "flip" or kind == "shift" or kind == "rotate" then
        transform(s, img, op)
      elseif kind == "paste" then
        paste(s, img, source(op.src), layer, fno, op)
      else
        error("unknown draw op: " .. tostring(kind))
      end
      n = n + 1
    end
    commit()
  end
  C.save(s)
  return { ops_applied = n, layer = layer.name, frames = frames }
end)
