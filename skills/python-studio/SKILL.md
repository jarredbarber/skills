---
name: python-studio
description: Headless multi-track music production in pure Python using SFZ sample libraries (sfizz), VST2/VST3/AU plugins (DawDreamer & Spotify Pedalboard), and FFmpeg mastering. Use when composing, arranging, mixing, or rendering music without a DAW GUI (including parallel multi-agent swarms).
---

# Python Studio

Compose, render, mix, and master multi-track music **100% headlessly in Python**—no DAW required, 15–30× faster than real-time, deterministic, and safe for parallel agent swarms (zero shared DAW socket contention).

## When to Use This Skill
- Creating original songs, arrangements, or stem renders entirely from Python scripts.
- Driving local `.sfz` sample libraries and/or installed VST2, VST3, or macOS AU (`.component`) instruments without opening Ableton/Logic/REAPER.
- Multi-agent music swarms where independent agents compose separate parts and render/audition in parallel.

## Core Workflow
1. **Use the canonical venv** at `~/.venvs/python-studio/bin/python` (has `pedalboard`, `dawdreamer`, `mido`, `numpy`, `scipy`). If it doesn't exist yet on this machine, follow `references/setup.md`. Discover installed instruments:
   ```bash
   ~/.venvs/python-studio/bin/python -c '
   import sys, pathlib; sys.path.insert(0, str(pathlib.Path("~/.claude/skills/python-studio").expanduser()))
   from studio import discover_sfz, discover_plugins
   print(discover_sfz())      # Local .sfz libraries under ~/.local/share/python-studio/sfz
   print(discover_plugins())  # Installed VST2 / VST3 / AU plugins on this machine
   '
   ```
2. **Start the Live Studio Dashboard** (zero-dependency stdlib—runs under system `python3` or the venv; lets the user watch renders, inspect the piano roll/mixer, and solo stems in the browser—see `references/dashboard.md`):
   ```bash
   python3 ~/.claude/skills/python-studio/dashboard.py --project /path/to/song-dir --port 8765
   ```
3. **Compose parts with `compose.py` & render via `studio.Session`** (run your script with `~/.venvs/python-studio/bin/python`):
   - Use the pure combinator DSL in `compose.py` (`P`, `scale`, `chord`, `voice_lead`, `melody`, `hold`, `arp`, `grid`, `bassline`, `cat`, `layer` / `|`, `.strum()`, `.swing()`, `.humanize()`, `.crescendo()`, `.clamp_range()`, `sustain_pedal()`, `cc_ramp()`) — every combinator returns a `Part` (`list[dict]`) compatible with `studio.py` and `ableton/abl.py`. See `references/compose-dsl.md`.
   - Render stems with `session.render_sfz_track(...)`, `session.render_vst_track(...)`, or register custom procedural/NumPy audio with `session.add_audio_track(...)` (only use standalone `render_sfz` / `render_vst` / `render_pedalboard_instrument` when you don't need the dashboard).
4. **Mix, master, listen, and iterate**:
   - **Always mix through `session.mix_and_master(..., export_stems=True)`** (`export_stems=True` is the default, and `save_wav=...` is supported for WAV+MP3 exports). The dashboard's **Solo (`S`)**, per-track **Waveforms**, and **Live Stem Mix** (real-time interactive `Gain/Pan/Mute` auditioning) require those exported stems.
   - **Always listen back to the rendered `.mp3` directly via `read_file`**—raw sample libraries frequently differ by 10–20 dB out of the box! Audit tonal balance, dynamics, and True Peak (`<= -1.0 dBFS`), then adjust gains/EQ/phrasing and re-render.

## Minimal Example
```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path("~/.claude/skills/python-studio").expanduser()))

from compose import bassline, hold, sustain_pedal, voice_lead
from pedalboard import Compressor, HighpassFilter, HighShelfFilter, Pedalboard, Reverb
from studio import mix_and_master, render_sfz

bpm, dur = 112.0, 12.0
chords = ["Dm9", "Bbmaj7", "Gm9", "A7sus4"]
piano_notes = hold(voice_lead(chords, center="C4"), beats_each=4, vel=72).strum(0.025, vel_tilt=6).humanize(seed=1)
bass_notes  = bassline(chords, beats_each=4, pattern="walking", vel=84).humanize(seed=2)

piano = render_sfz("grand_piano", piano_notes, bpm, dur, cc_events=sustain_pedal([0, 4, 8, 12]))
bass  = render_sfz("upright_bass_pizz", bass_notes, bpm, dur)

stats = mix_and_master(
    [
        {"name": "Bass",  "audio": bass,  "pan": 0.0,   "gain_db": 6.0,  "room_send": 0.06},
        {"name": "Piano", "audio": piano, "pan": -0.20, "gain_db": -2.0, "room_send": 0.18,
         "board": Pedalboard([HighpassFilter(75.0), HighShelfFilter(5500.0, -2.5), Compressor(-18.0, 2.0)])},
    ],
    out_mp3="renders/sketch.mp3",
    room_reverb=Reverb(room_size=0.40, damping=0.68, wet_level=1.0, dry_level=0.0),
)
print(stats)  # {'lufs': ..., 'lra': ..., 'peak_dbfs': ..., 'duration_sec': ..., 'path': ...}
```

## Reference Guides (Read Only What You Need)
- **[references/compose-dsl.md](references/compose-dsl.md)** — Pure functional music combinator library (`compose.py`): chords, scales, voice leading, `melody`, `hold`, `arp`, `grid`, `bassline`, `cat`, `|` layering, `strum`, `swing`, `humanize`, `clamp_range`, and CC automation (`sustain_pedal`, `cc_ramp`, `cc_lfo`).
- **[references/dashboard.md](references/dashboard.md)** — Running the zero-dependency Live Studio Dashboard UI (`dashboard.py`) and instrumenting scripts with `studio.Session` for real-time piano roll, mixer, stem soloing, and pass history.
- **[references/setup.md](references/setup.md)** — Installing the Python venv (`pedalboard`, `dawdreamer`, `mido`, `numpy`, `scipy`), `sfizz_render`, `ffmpeg`, environment variables, and running a 5-second self-test.
- **[references/instruments.md](references/instruments.md)** — Curated free `.sfz` libraries (GitHub `sfzinstruments` catalog across jazz, orchestral, keys, bass, winds, drums), free VST3/AU synths & samplers, GM drum MIDI note map, and inspecting `.sfz` headers for pitch ranges & MIDI CCs.
- **[references/vst-hosting.md](references/vst-hosting.md)** — Choosing DawDreamer vs. Pedalboard, handling multi-out VSTs, pumping macOS `CFRunLoopRunInMode` for async-loading samplers (e.g. Toontrack EZdrummer), saving/loading binary `.state` presets, and `arm64` vs `x86_64` caveats.
- **[references/mixing-and-composition.md](references/mixing-and-composition.md)** — MIDI humanization (swing, chord top-voice emphasis, grace-note scoops, CC vibrato/expression), Pedalboard mix/master recipes by genre, shared room sends, and the mandatory listen-back audit checklist.
