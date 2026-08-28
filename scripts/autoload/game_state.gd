extends Node
## GameState — global save/load and story flags.
##
## Autoloaded as `GameState`. Holds the narrative flags set by dialogue
## choices and persists them to user://save.json so "Continue" works.
##
## Save versioning: SAVE_VERSION is bumped whenever the save's shape changes
## (a new top-level key, a renamed field, etc). `_MIGRATIONS` holds one step
## per version, keyed by the version it upgrades *from*, so load_game() can
## walk an old save forward instead of silently trusting its shape. A v1
## save must always load cleanly in later builds — see issue #13.

signal state_changed

const SAVE_PATH := "user://save.json"
const SAVE_VERSION := 1

## Story flags set during play, e.g. {"trusted_edith": true}.
var flags: Dictionary = {}
## Path of the scene the player should resume into.
var current_scene: String = "res://scenes/game.tscn"

## One migration step per version: _MIGRATIONS[v] upgrades a save from
## version v to v + 1. Add a new entry whenever SAVE_VERSION is bumped —
## never remove or rewrite an old one, or older saves stop loading cleanly.
## Example for the next bump, once the lamp room actually adds a field:
##   1: "_migrate_1_to_2",
##   func _migrate_1_to_2(d: Dictionary) -> Dictionary:
##       d["visited_lamp_room"] = d.get("visited_lamp_room", false)
##       d["version"] = 2
##       return d
const _MIGRATIONS: Dictionary = {
	0: "_migrate_0_to_1",
}


func set_flag(name: String, value: Variant) -> void:
	flags[name] = value
	state_changed.emit()


func get_flag(name: String, default: Variant = false) -> Variant:
	return flags.get(name, default)


func new_game() -> void:
	flags.clear()
	current_scene = "res://scenes/game.tscn"
	state_changed.emit()


func has_save() -> bool:
	return FileAccess.file_exists(SAVE_PATH)


func save_game() -> bool:
	var payload := {
		"version": SAVE_VERSION,
		"scene": current_scene,
		"flags": flags,
	}
	var file := FileAccess.open(SAVE_PATH, FileAccess.WRITE)
	if file == null:
		push_error("GameState: could not open save file for writing.")
		return false
	file.store_string(JSON.stringify(payload, "\t"))
	file.close()
	return true


func load_game() -> bool:
	if not has_save():
		return false
	var file := FileAccess.open(SAVE_PATH, FileAccess.READ)
	if file == null:
		push_error("GameState: could not open save file for reading.")
		return false
	var text := file.get_as_text()
	file.close()

	var parsed: Variant = JSON.parse_string(text)
	if typeof(parsed) != TYPE_DICTIONARY:
		push_error("GameState: save file is corrupt.")
		return false

	var data: Dictionary = _migrate(parsed)
	current_scene = data.get("scene", "res://scenes/game.tscn")
	var loaded_flags: Variant = data.get("flags", {})
	flags = loaded_flags if typeof(loaded_flags) == TYPE_DICTIONARY else {}
	state_changed.emit()
	return true


## Brings a raw parsed save dictionary up to SAVE_VERSION, applying each step
## in `_MIGRATIONS` in order. Pure function of its input — no file or node
## access — so it's easy to reason about (and unit-test) in isolation.
## A save from a *newer* build (version > SAVE_VERSION) is left as-is rather
## than migrated backwards; callers still fall back to safe defaults via
## Dictionary.get() for any field this build doesn't know about yet.
func _migrate(data: Dictionary) -> Dictionary:
	var raw_version: Variant = data.get("version")
	var version: int = int(raw_version) if (raw_version is int or raw_version is float) else 0

	while version < SAVE_VERSION and _MIGRATIONS.has(version):
		data = call(_MIGRATIONS[version], data)
		version = int(data.get("version", version + 1))

	if version < SAVE_VERSION:
		push_warning(
			"GameState: save is version %d with no migration path to %d; loading with defaults for any newer fields." % [version, SAVE_VERSION]
		)
	elif version > SAVE_VERSION:
		push_warning(
			"GameState: save is version %d, newer than this build (%d); unrecognized fields will be ignored." % [version, SAVE_VERSION]
		)
	return data


## v0 -> v1: the earliest shape this build recognizes is a save missing (or
## with a malformed) `version` field entirely — hand-edited, truncated, or
## simply older than versioning existed. Backfill `scene`/`flags` so every
## downstream .get() call sees a well-shaped dictionary either way.
func _migrate_0_to_1(data: Dictionary) -> Dictionary:
	data["scene"] = data.get("scene", "res://scenes/game.tscn")
	var flags_val: Variant = data.get("flags", {})
	data["flags"] = flags_val if typeof(flags_val) == TYPE_DICTIONARY else {}
	data["version"] = 1
	return data


func delete_save() -> void:
	if has_save():
		DirAccess.remove_absolute(SAVE_PATH)
