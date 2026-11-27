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
3. **Compose humanized MIDI parts & render via `studio.Session`** (run your composition script with `~/.venvs/python-studio/bin/python`):
   - Build notes with `N(pitch, start_beat, dur_beats, velocity)` + optional CC tuples `[(beat, cc, val), ...]`.
   - Render stems with `session.render_sfz_track(...)`, `session.render_vst_track(...)`, or standalone `render_sfz` / `render_vst` / `render_pedalboard_instrument`.
4. **Mix, master, listen, and iterate**:
   - Call `session.mix_and_master(tracks, out_mp3=..., label=..., room_reverb=..., master_board=...)` to export playable solo stems, master 320k MP3, EBU R128 loudness stats, and live dashboard state.
   - **Always listen back to the rendered `.mp3` directly via `read_file`**—raw sample libraries frequently differ by 10–20 dB out of the box! Audit tonal balance, dynamics, and True Peak (`<= -1.0 dBFS`), then adjust gains/EQ/phrasing and re-render.

## Minimal Example
```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))  # or path to this skill directory

from pedalboard import Compressor, HighpassFilter, HighShelfFilter, Pedalboard, Reverb
from studio import N, mix_and_master, render_sfz, render_vst

bpm, dur = 120.0, 20.0
piano = render_sfz("grand_piano", [N(60, 0, 2, 82), N(64, 0, 2, 78), N(67, 0, 2, 86)], bpm, dur)
bass  = render_sfz("upright_bass_pizz", [N(36, 0, 2, 88)], bpm, dur)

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
- **[references/dashboard.md](references/dashboard.md)** — Running the zero-dependency Live Studio Dashboard UI (`dashboard.py`) and instrumenting scripts with `studio.Session` for real-time piano roll, mixer, stem soloing, and pass history.
- **[references/setup.md](references/setup.md)** — Installing the Python venv (`pedalboard`, `dawdreamer`, `mido`, `numpy`, `scipy`), `sfizz_render`, `ffmpeg`, environment variables, and running a 5-second self-test.
- **[references/instruments.md](references/instruments.md)** — Curated free `.sfz` libraries (GitHub `sfzinstruments` catalog across jazz, orchestral, keys, bass, winds, drums), free VST3/AU synths & samplers, GM drum MIDI note map, and inspecting `.sfz` headers for pitch ranges & MIDI CCs.
- **[references/vst-hosting.md](references/vst-hosting.md)** — Choosing DawDreamer vs. Pedalboard, handling multi-out VSTs, pumping macOS `CFRunLoopRunInMode` for async-loading samplers (e.g. Toontrack EZdrummer), saving/loading binary `.state` presets, and `arm64` vs `x86_64` caveats.
- **[references/mixing-and-composition.md](references/mixing-and-composition.md)** — MIDI humanization (swing, chord top-voice emphasis, grace-note scoops, CC vibrato/expression), Pedalboard mix/master recipes by genre, shared room sends, and the mandatory listen-back audit checklist.
