# Live Studio Dashboard UI

`python-studio` ships with a zero-dependency local web dashboard (`dashboard.py` + `dashboard.html`) so the user can watch renders happen in real time, inspect the MIDI piano roll and mixer/FX chains, solo individual processed stems, jump to section locators, and A/B compare render passes in the browser.

## 1. Start the Dashboard Server (Background Daemon)

Launch `dashboard.py` pointed at the song's project directory before running your composition/render script:

```bash
python3 ~/.claude/skills/python-studio/dashboard.py --project /path/to/song-dir --port 8765
```

- Uses only Python standard library (`ThreadingHTTPServer`, HTTP `Range` audio streaming)—zero extra installs.
- Binds to `http://127.0.0.1:8765` and polls `<project>/.studio/session.json` every `1.2s`.
- Open `http://127.0.0.1:8765` in the user's browser (or via the `browser` subagent).

## 2. Instrument Your Render Script With `studio.Session`

Replace bare `render_sfz`/`render_vst`/`mix_and_master` calls with a `Session` instance so every render step streams live to `<project>/.studio/session.json`:

```python
from studio import Session

session = Session(
    project_dir="/path/to/song-dir",
    title="My Track",
    subtitle="Acoustic Jazz Quartet · Zero-DAW Render",
    bpm=168.0,
    time_sig="5/4",
    key="D minor",
    total_beats=420.0,
    sections=[
        {"name": "01 Intro", "beat": 0.0},
        {"name": "02 Head", "beat": 20.0},
    ],
)

drums = session.render_vst_track("drums", "Jazz Drums", "ezdrummer", drum_notes, duration_sec=152.5)
piano = session.render_sfz_track("piano", "Grand Piano", "grand_piano", piano_notes, duration_sec=152.5)

stats = session.mix_and_master(
    [
        {"id": "drums", "name": "Jazz Drums", "audio": drums, "pan": 0.14, "gain_db": -2.0, "room_send": 0.05, "board": drum_fx},
        {"id": "piano", "name": "Grand Piano", "audio": piano, "pan": -0.22, "gain_db": -3.0, "room_send": 0.18, "board": piano_fx},
    ],
    out_mp3="/path/to/song-dir/renders/my_track_final.mp3",
    label="Pass 2 (Final)",
    notes_summary="Balanced Alto Sax & Double Bass; eased master comp",
    room_reverb=room,
    master_board=master,
    export_stems=True,  # writes playable solo stems under .studio/stems/
)
```

## 3. What the Dashboard Displays

- **Header & Live Status**: Song metadata (BPM, meter, key) + live pulsing status (`RENDERING` → `MIXING` → `READY`).
- **Master Transport & Scrubber**: Play/Pause (`Spacebar`), live `BAR · BEAT` timecode, interactive Canvas waveform with section divider lines, and clickable section locator pills.
- **Arrangement & Piano Roll**: Color-coded per-track lanes rendering the actual MIDI notes (toggleable to processed audio waveforms) with a synced 60fps playhead.
- **Studio Mixer & Stem Solo**: Per-track Gain (dB), Pan, Room Send %, raw peak dBFS, FX chain badges, and one-click **Solo** to audition any processed stem in sync at the current playhead timestamp.
- **Pass History & EBU R128 Telemetry**: A/B click-to-switch between render passes (`Pass 1`, `Final`, etc.) with LUFS, LRA, and True Peak dBFS status badges + live timestamped build log.
