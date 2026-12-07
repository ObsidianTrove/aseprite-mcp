-- Measure the painted width of each glyph cell on a font sheet (frame 1, flattened).
-- Params: path, glyph_w, glyph_h, count

local C = dofile(app.params.lib)

C.run(function(p)
  local s = C.open(p.path)
  local gw, gh = p.glyph_w, p.glyph_h
  local columns = math.floor(s.width / gw)
  assert(columns > 0 and math.floor(s.height / gh) * columns >= p.count,
    "the sheet has too few " .. gw .. "x" .. gh .. " cells for " .. p.count .. " characters")
  local img = Image(s.width, s.height, ColorMode.RGB)
  img:clear()
  img:drawSprite(s, 1)
  local widths = {}
  for i = 0, p.count - 1 do
    local ox, oy = (i % columns) * gw, math.floor(i / columns) * gh
    local width = 0
    for y = 0, gh - 1 do
      for x = width, gw - 1 do
        if app.pixelColor.rgbaA(img:getPixel(ox + x, oy + y)) > 0 then width = x + 1 end
      end
    end
    widths[i + 1] = width
  end
  return { columns = columns, width = s.width, height = s.height, widths = widths }
end)
