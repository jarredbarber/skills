---
name: ableton
description: Compose and edit music in Ableton Live through the AbletonMCP Remote Script. Use when writing or changing MIDI clips, building an arrangement, or loading instruments and effects in Live.
author: Jarred Barber
---

# Ableton

You compose blind: you see note numbers, beat positions, velocities, and preset names, never audio. The human is the ear. Work in small, auditionable moves and let their feedback steer.

## Tools

Two ways in, same Remote Script on `localhost:9877`:

- **MCP tools** (`mcp__AbletonMCP__*`) for one-off reads and small edits.
- **`abl.py`** (beside this file) for anything with more than a few dozen notes, any batch of calls, or arrangement placement. It talks to the socket directly, so note lists never pass through a tool call.

```python
import sys; sys.path.insert(0, "/Users/jarred/.claude/skills/ableton"); from abl import *
print(tracks())                                   # orient first: tracks, slot names
clip(5, 2, 16, "Chorus", hold([[60,63,67]], 4))   # create/replace + fill a session clip
place(5, 2, 64, 224)                              # copy into arrangement at beats 64, 224
```

Write a generator in Python and send the result; read `help(abl)` for the helpers (`seq`, `hold`, `arp`, `grid`, `shift`, `rewrite`, `arr`, `browse`). Run `python3 abl.py` after editing the library; it self-checks the pure helpers.

## Setup check

- Nothing listening on 9877 → AbletonMCP isn't selected as a Control Surface (Settings → Link, Tempo & MIDI). Have the human select it.
- An MCP call reports a capability "missing" after the script was reloaded → call `get_remote_script_info` once; the server re-handshakes.
- A call hangs → Live is blocked (modal dialog, save, preset load). Ask the human to check Live before retrying.

## Live gotchas

- **Units**: beats, 4 per bar. MIDI 60 = C3 in Live's naming.
- **Arrangement copies are snapshots.** Editing a session clip does not change its arrangement copies; `place` it again afterwards.
- **Placing overwrites** whatever arrangement material sits under the new clip. To blank a region, place an empty clip there (there is no arrangement delete).
- **Locators** fail intermittently while transport runs; `stop_playback` first, retry once.
- **Back to Arrangement**: firing session clips makes those tracks ignore the arrangement until the human clicks Back to Arrangement. Remind them after you fire clips.
- **Loading**: an instrument replaces the track's instrument; an audio effect appends after it. Effect URIs are `query:AudioFx#<Name>`.
- **Device parameters** are mostly normalised 0–1; read `get_device_parameters` for index, min, max before setting.
- **Drum racks**: read pad names from `get_device_parameters` on the rack (chains appear in order from note 36 up) before assuming a GM layout.
- **Presets**: pick by name from `browse("sounds/<Category>", "keyword")`. A `.adv` is a bare instrument preset; an `.adg` rack may carry its own MIDI effects (an "Arp" rack re-arpeggiates your notes).

## Working with the human

- Lead with musical intent in theory terms (chords as scale degrees, where the bass locks to the kick, why a note rubs), then build it. That is the part they cannot see in Live.
- After each change, name what to listen for and where (clip slot or locator).
- Their corrections are about feel, which you cannot check. Treat each one as data about their taste and carry it forward in the session: denser vs sparser, riff vs chord-following, genre references.
- Leave mix balance to them unless asked; distortion and new layers will shift their levels, so say so.
