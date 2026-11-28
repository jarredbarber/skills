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

## 3. What the Dashboard Displays & Interactive AI Feedback

- **Transport Bar & Live VU Meter**: Play/Pause (`Space`), Return to Start (`0`/`Enter`), Loop toggle, live `BAR.BEAT` + timecode LCD, clickable **BPM** override, active monitor readout, and a real-time Web Audio L/R stereo level meter.
- **Aligned Arrangement & Piano Roll**: Shared bar ruler + section jump markers directly above the Master waveform and per-track MIDI/waveform lanes with a single continuous vertical playhead.
- **Interactive Console & Live Stem Mix**: Drag **Gain (dB)**, **Pan**, and **Room Send (%)** sliders directly on any channel strip (double-click any slider or readout to reset to baseline) and toggle **M (Mute)** or **S (Solo)**. **Stems are required for Solo (`S`), per-track Waveforms, and Live Stem Mix** — `Session.mix_and_master()` exports them automatically by default (`export_stems=True`), including custom NumPy synth tracks registered via `session.add_audio_track(...)`. When stems are present, dragging Gain/Pan or toggling Mute automatically engages **LIVE STEM MIX** so you hear your edits in real time through Web Audio (click `LIVE STEM MIX: ON` to A/B back against the mastered MP3).
- **Timestamped Note Pinning (`N` or Double-Click)**: Press `N` at the playhead (or double-click on the ruler, master waveform, or a specific track lane) to drop a bar/time-stamped comment pinned directly to the timeline.
- **1-Click Copyable AI Feedback**: Open the **AI Feedback** tab (or click **COPY FEEDBACK** in the top bar) to copy a structured, diff-only summary of all mix deltas, tempo nudges, muted tracks, and timeline pins ready to paste straight back to the agent. Drafts persist per project + render in `localStorage`.
- **Renders & EBU R128 Telemetry**: A/B switch between render passes (`Pass 1`, `Final`, or individual soundtrack cues) with integrated LUFS, LRA, True Peak dBFS, and the live Session Log.
