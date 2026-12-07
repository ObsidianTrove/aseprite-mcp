# Loads exported resources in a real Godot engine and prints what the engine sees as JSON.
# Usage: godot --headless --path <project> --script godot_probe.gd -- res://a.tres ...
extends SceneTree


func _init() -> void:
	var report := {}
	for path in OS.get_cmdline_user_args():
		var res: Resource = load(path)
		report[path] = null if res == null else _describe(res)
	print("PROBE " + JSON.stringify(report))
	quit()


func _describe(res: Resource) -> Dictionary:
	var info := {"class": res.get_class(), "placeholder": res.get_meta("placeholder", false)}
	if res is SpriteFrames:
		var animations := {}
		for name in res.get_animation_names():
			var durations := []
			for i in res.get_frame_count(name):
				durations.append(res.get_frame_duration(name, i))
			var texture: Texture2D = res.get_frame_texture(name, 0)
			animations[name] = {
				"durations": durations,
				"fps": res.get_animation_speed(name),
				"loop": res.get_animation_loop(name),
				"size": [texture.get_width(), texture.get_height()],
			}
		info["animations"] = animations
		if res.has_meta("slices"):
			var slices := {}
			var rects: Dictionary = res.get_meta("slices")
			for name in rects:
				var r: Rect2 = rects[name]
				slices[name] = [r.position.x, r.position.y, r.size.x, r.size.y]
			info["slices"] = slices
		if res.has_meta("boxes"):
			var boxes: Dictionary = res.get_meta("boxes")
			var widths := {}
			for name in boxes:
				for animation in boxes[name]:
					widths["%s/%s" % [name, animation]] = boxes[name][animation].map(
						func(r: Rect2) -> float: return r.size.x)
			info["box_widths"] = widths
	elif res is AudioStreamWAV:
		info["length"] = res.get_length()
		info["loops"] = res.loop_mode != AudioStreamWAV.LOOP_DISABLED
	elif res is TileSet:
		_describe_tileset(res, info)
	elif res is StyleBoxTexture:
		info["margins"] = [
			res.texture_margin_left, res.texture_margin_top,
			res.texture_margin_right, res.texture_margin_bottom,
		]
	elif res is Font:
		var sizes := {}
		for c in ["1", "8", " "]:
			sizes[c] = res.get_string_size(c, HORIZONTAL_ALIGNMENT_LEFT, -1, 8).x
		info["widths"] = sizes
	return info


func _describe_tileset(tile_set: TileSet, info: Dictionary) -> void:
	var atlas: TileSetAtlasSource = tile_set.get_source(tile_set.get_source_id(0))
	info["tiles"] = atlas.get_tiles_count()
	if tile_set.get_physics_layers_count():
		var collision := {}
		for at in [Vector2i(0, 0), Vector2i(1, 0), Vector2i(2, 0)]:
			if not atlas.has_tile(at):
				continue
			var data := atlas.get_tile_data(at, 0)
			if data.get_collision_polygons_count(0):
				var points := []
				for p in data.get_collision_polygon_points(0, 0):
					points.append([p.x, p.y])
				collision["%d,%d" % [at.x, at.y]] = {
					"points": points,
					"one_way": data.is_collision_polygon_one_way(0, 0),
				}
		info["collision"] = collision
	if tile_set.get_terrain_sets_count():
		info["terrain"] = tile_set.get_terrain_name(0, 0)
		info["autotile"] = _autotile(tile_set)


# Paint a 3x3 block with one diagonal hole through Godot's terrain system and report which
# neighbours each chosen tile claims to connect to.
func _autotile(tile_set: TileSet) -> Dictionary:
	var layer := TileMapLayer.new()
	layer.tile_set = tile_set
	var cells: Array[Vector2i] = []
	for y in 3:
		for x in 3:
			if Vector2i(x, y) != Vector2i(2, 0):
				cells.append(Vector2i(x, y))
	layer.set_cells_terrain_connect(cells, 0, 0)
	var neighbours := {
		"top": TileSet.CELL_NEIGHBOR_TOP_SIDE,
		"right": TileSet.CELL_NEIGHBOR_RIGHT_SIDE,
		"bottom": TileSet.CELL_NEIGHBOR_BOTTOM_SIDE,
		"left": TileSet.CELL_NEIGHBOR_LEFT_SIDE,
	}
	if tile_set.get_terrain_set_mode(0) == TileSet.TERRAIN_MODE_MATCH_CORNERS_AND_SIDES:
		neighbours["top_right"] = TileSet.CELL_NEIGHBOR_TOP_RIGHT_CORNER
		neighbours["top_left"] = TileSet.CELL_NEIGHBOR_TOP_LEFT_CORNER
		neighbours["bottom_right"] = TileSet.CELL_NEIGHBOR_BOTTOM_RIGHT_CORNER
		neighbours["bottom_left"] = TileSet.CELL_NEIGHBOR_BOTTOM_LEFT_CORNER
	var result := {}
	for cell in [Vector2i(0, 0), Vector2i(1, 1), Vector2i(2, 2)]:
		var data := layer.get_cell_tile_data(cell)
		var joined := []
		for name in neighbours:
			if data.get_terrain_peering_bit(neighbours[name]) == 0:
				joined.append(name)
		joined.sort()
		result["%d,%d" % [cell.x, cell.y]] = joined
	layer.free()
	return result
