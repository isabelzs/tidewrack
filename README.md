# Tidewrack

A narrative adventure set on a fog-bound island off the Washington coast. You
are the new keeper of **Cape Marrow Light**. The keeper before you, Edith Vane,
rowed out into the fog eleven days ago and did not come back.

Built solo by **Fogline Games** (Seattle) in **Godot 4**, shipping to Steam.

> **Status:** Vertical slice. Title screen → the lighthouse ground floor → a
> branching conversation with save/load. See [`docs/milestones.md`](docs/milestones.md)
> for the road to launch.

## Controls

| Action        | Key                     |
|---------------|-------------------------|
| Move          | Arrow keys              |
| Interact      | Enter / Space           |
| Advance / skip line | Enter / Space     |
| Pause / back  | Esc                     |

The game uses only Godot's built-in input actions, so it works with no input
remapping (controller support and remappable keys are a Public Demo milestone).

## Running it

Requires **Godot 4.3+** (standard, non-.NET build).

```bash
# Open in the editor
godot -e --path .

# Or run directly
godot --path .
```

The main scene is `scenes/main_menu.tscn`. Saves are written to Godot's
`user://save.json` (per-OS user data dir).

## Project layout

```
tidewrack/
├── project.godot            # engine config; registers the two autoloads
├── scenes/                  # thin .tscn wrappers (root node + script)
│   ├── main_menu.tscn
│   ├── game.tscn            # the vertical-slice level
│   └── ui/{dialogue_box,settings}.tscn
├── scripts/
│   ├── autoload/
│   │   ├── game_state.gd     # story flags + save/load  (autoload: GameState)
│   │   └── dialogue_manager.gd  # branching graph player (autoload: DialogueManager)
│   ├── main_menu.gd, settings.gd
│   ├── game.gd               # builds the level + HUD + pause menu
│   ├── player.gd             # top-down movement (Player)
│   ├── interactable.gd       # examinable world object (Interactable)
│   └── dialogue_box.gd       # dialogue UI, listens to DialogueManager
├── data/dialogue/
│   └── keeper_intro.json     # the keeper's-log conversation
├── assets/{sprites,audio,fonts}/   # placeholder art for now
├── tests/
│   ├── validate_dialogue.py        # engine-free dialogue-graph checker
│   ├── validate_save_migration.py  # engine-free save-migration checker
│   └── fixtures/                   # sample save files for the above
└── docs/                     # GDD, narrative bible, milestones, credits
```

**Design note:** UI and levels are constructed in GDScript rather than authored
as large scene files. This keeps `.tscn` files small and reviewable in diffs and
avoids merge pain — a deliberate choice for a one-person studio.

## The dialogue system

Conversations are plain JSON graphs in `data/dialogue/`. Each node is either a
linear line (`"next": "<id>"`, or `null` to end) or a choice node (`"choices"`).
Any node can set story flags via `"set_flag"`, which `GameState` persists.

```json
{
  "start": { "speaker": "Edith", "text": "…", "next": "choice1" },
  "choice1": {
    "text": "…",
    "choices": [
      { "text": "Trust her", "next": "end", "set_flag": { "trusted_edith": true } }
    ]
  },
  "end": { "speaker": "", "text": "…", "next": null }
}
```

## Verifying changes

```bash
# Validate every dialogue graph (targets resolve, has an ending, no orphans)
python3 tests/validate_dialogue.py

# Validate GameState's save-version migration path against sample saves
python3 tests/validate_save_migration.py

# In-engine checks (requires Godot on PATH)
godot --headless --path . --check-only   # parse all scripts
```

> The GDScript in this build was authored without a local Godot install, so it
> has been checked statically and via the dialogue/save validators, **not**
> yet run in the engine. First engine open may surface minor fixups — tracked
> in the issue list.

### Manual QA checklist

A couple of fixes touch runtime input/UI timing that only the two validators
above can't cover without Godot itself. Once you have an engine open:

- **Save migration (issue #13):** drop one of `tests/fixtures/save_*.json` in
  as `user://save.json`, hit *Continue* from the title screen, and confirm the
  keeper resumes with the right flags/scene instead of a corrupt or reset
  state. `save_legacy_no_version.json` and `save_malformed_flags.json` are the
  interesting ones — they simulate saves from before this migration path
  existed.
- **Dialogue choice debounce (issue #5):** open the radio or logbook
  conversation and mash Enter through a choice line as the typewriter effect
  finishes. Confirm no choice gets auto-selected before the buttons are
  visibly enabled — you should always see the options before one fires.
