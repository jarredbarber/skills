"""vibecomposer: Generic headless multi-track audio engine in pure Python.

Renders MIDI through:
  - SFZ sample libraries (via `sfizz_render`)
  - VST2 / VST3 instrument plugins (via `dawdreamer`, with macOS CFRunLoop async-preload pump)
  - Stereo AU / VST3 instrument plugins (via Spotify `pedalboard`)
  - SF2 SoundFonts (optional fallback via `fluidsynth`)

Mixes & masters via Spotify `pedalboard` + `ffmpeg` (320k MP3 / WAV + EBU R128 loudness metering).
Includes `Session` for live JSON state, stem previews, and real-time Studio Dashboard UI updates.
Zero DAW GUI required. Portable across macOS (Apple Silicon / Intel) and Linux.
"""
from __future__ import annotations

import ctypes
import json
import math
import os
import platform
import shutil
import subprocess
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import mido
import numpy as np
from pedalboard import (
    Compressor,
    HighpassFilter,
    Limiter,
    Pedalboard,
    Reverb,
    load_plugin,
)
from pedalboard.io import AudioFile

_DEFAULT_HOME = Path.home() / ".local/share/vibecomposer"
if not _DEFAULT_HOME.exists() and (Path.home() / ".local/share/python-studio").exists():
    _DEFAULT_HOME = Path.home() / ".local/share/python-studio"

STUDIO_HOME = Path(
    os.environ.get("VIBECOMPOSER_HOME")
    or os.environ.get("PYTHON_STUDIO_HOME")
    or _DEFAULT_HOME
).expanduser()
SFZ_ROOT = Path(
    os.environ.get("VIBECOMPOSER_SFZ_DIR")
    or os.environ.get("PYTHON_STUDIO_SFZ_DIR")
    or (STUDIO_HOME / "sfz")
).expanduser()


def find_sfizz() -> str:
    """Locate the `sfizz_render` executable via env var, PATH, or standard install locations."""
    candidates = [
        os.environ.get("VIBECOMPOSER_SFIZZ"),
        os.environ.get("PYTHON_STUDIO_SFIZZ"),
        shutil.which("sfizz_render"),
        shutil.which("sfizz-render"),
        str(STUDIO_HOME / "sfizz/usr/local/bin/sfizz_render"),
        str(STUDIO_HOME / "sfizz/bin/sfizz_render"),
        "/usr/local/bin/sfizz_render",
        "/opt/homebrew/bin/sfizz_render",
    ]
    for c in candidates:
        if c and Path(c).is_file():
            return str(c)
    raise FileNotFoundError(
        "sfizz_render not found. See references/setup.md or set VIBECOMPOSER_SFIZZ."
    )


def discover_sfz(root: str | Path | None = None) -> dict[str, str]:
    """Scan SFZ_ROOT recursively and return {stem_lower: absolute_path} for all .sfz files."""
    base = Path(root).expanduser() if root else SFZ_ROOT
    found: dict[str, str] = {}
    if not base.exists():
        return found
    for p in sorted(base.rglob("*.sfz")):
        found[p.stem.lower()] = str(p)
    return found


def discover_plugins() -> dict[str, list[str]]:
    """Scan standard OS plugin folders and return {'vst': [...], 'vst3': [...], 'au': [...]}."""
    home = Path.home()
    sys_name = platform.system()
    if sys_name == "Darwin":
        dirs = {
            "vst":  [Path("/Library/Audio/Plug-Ins/VST"), home / "Library/Audio/Plug-Ins/VST"],
            "vst3": [Path("/Library/Audio/Plug-Ins/VST3"), home / "Library/Audio/Plug-Ins/VST3"],
            "au":   [Path("/Library/Audio/Plug-Ins/Components"), home / "Library/Audio/Plug-Ins/Components"],
        }
        exts = {"vst": "*.vst", "vst3": "*.vst3", "au": "*.component"}
    else:
        dirs = {
            "vst":  [Path("/usr/lib/vst"), Path("/usr/local/lib/vst"), home / ".vst"],
            "vst3": [Path("/usr/lib/vst3"), Path("/usr/local/lib/vst3"), home / ".vst3"],
            "au":   [],
        }
        exts = {"vst": "*.so", "vst3": "*.vst3", "au": "*.component"}

    out: dict[str, list[str]] = {"vst": [], "vst3": [], "au": []}
    for kind, paths in dirs.items():
        for d in paths:
            if d.exists():
                for item in sorted(d.glob(exts[kind])):
                    out[kind].append(str(item))
    return out


def resolve_sfz(query: str, root: str | Path | None = None) -> str:
    """Resolve an exact path, convenience alias, or fuzzy substring query to a local .sfz path."""
    p = Path(query).expanduser()
    if p.is_file():
        return str(p)

    aliases = {
        "grand_piano": ["splendid grand", "salamander", "grand piano", "piano"],
        "upright_bass_pizz": ["bass_pizz", "pizz", "upright", "double-bass", "bass"],
        "upright_bass_arco": ["bass_arco", "arco"],
        "alto_sax": ["alto sax", "altosax"],
        "tenor_sax": ["tenor sax", "tenorsax"],
        "soprano_sax": ["soprano sax", "sopranosax"],
        "bari_sax": ["baritone sax", "bari sax", "barisax"],
    }
    catalog = discover_sfz(root)
    terms = aliases.get(query.lower(), [query.lower()])
    for term in terms:
        matches = [path for name, path in catalog.items() if term in name or term in path.lower()]
        if matches:
            matches.sort(key=lambda s: ("(nl)" in s.lower(), len(s)))
            return matches[0]
    raise FileNotFoundError(
        f"No local .sfz matching {query!r} under {root or SFZ_ROOT}. "
        f"Available: {list(catalog.keys())[:15]}"
    )


def resolve_plugin(query: str, kinds: tuple[str, ...] = ("vst3", "vst", "au")) -> str:
    """Resolve an exact plugin path or case-insensitive name substring across installed VST3/VST/AU plugins."""
    p = Path(query).expanduser()
    if p.exists():
        return str(p)
    q = query.lower()
    plugins = discover_plugins()
    for kind in kinds:
        for path in plugins.get(kind, []):
            if q in Path(path).stem.lower():
                return path
    raise FileNotFoundError(f"No installed plugin ({kinds}) matching {query!r}.")


def N(pitch: int, start: float, dur: float, vel: int = 80) -> dict[str, Any]:
    """Create a note event dict: pitch (0..127), start (beats), dur (beats), vel (1..127)."""
    return {
        "pitch": int(pitch),
        "start_time": float(start),
        "duration": max(0.02, float(dur)),
        "velocity": max(1, min(127, int(vel))),
    }


def _pump_macos_runloop(seconds: float) -> None:
    """Pump macOS CoreFoundation main run loop so Cocoa async-loading plugins finish preloading samples."""
    if platform.system() != "Darwin" or seconds <= 0:
        if seconds > 0:
            time.sleep(seconds)
        return
    cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    mode = ctypes.c_void_p.in_dll(cf, "kCFRunLoopDefaultMode")
    cf.CFRunLoopRunInMode.argtypes = [ctypes.c_void_p, ctypes.c_double, ctypes.c_bool]
    cf.CFRunLoopRunInMode.restype = ctypes.c_int32
    end = time.time() + seconds
    while time.time() < end:
        cf.CFRunLoopRunInMode(mode, 0.05, False)


def write_midi(
    notes: list[dict[str, Any]],
    bpm: float,
    out_path: str | Path,
    cc_events: list[tuple[float, int, int]] | None = None,
    channel: int = 0,
    ticks_per_beat: int = 960,
    end_beat: float | None = None,
) -> Path:
    """Write note dicts and optional CC tuples [(beat, cc_num, val), ...] to a Type-0 MIDI file."""
    mid = mido.MidiFile(type=0, ticks_per_beat=ticks_per_beat)
    track = mido.MidiTrack()
    mid.tracks.append(track)
    track.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(bpm), time=0))

    events: list[tuple[int, int, mido.Message]] = []
    if cc_events:
        for beat, cc, val in cc_events:
            tick = max(0, int(round(beat * ticks_per_beat)))
            events.append((
                tick, 0,
                mido.Message("control_change", channel=channel, control=int(cc), value=max(0, min(127, int(val))), time=0),
            ))

    for n in notes:
        t_on = max(0, int(round(n["start_time"] * ticks_per_beat)))
        t_off = max(t_on + 1, int(round((n["start_time"] + n["duration"]) * ticks_per_beat)))
        p = max(0, min(127, int(n["pitch"])))
        v = max(1, min(127, int(n["velocity"])))
        events.append((t_on, 2, mido.Message("note_on", channel=channel, note=p, velocity=v, time=0)))
        events.append((t_off, 1, mido.Message("note_off", channel=channel, note=p, velocity=0, time=0)))

    events.sort(key=lambda e: (e[0], e[1]))
    cur = 0
    for tick, _, msg in events:
        msg.time = tick - cur
        track.append(msg)
        cur = tick

    end_tick = max(cur, int(round(end_beat * ticks_per_beat))) if end_beat is not None else cur
    track.append(mido.MetaMessage("end_of_track", time=end_tick - cur))

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    mid.save(str(out_path))
    return out_path


def _ensure_stereo_length(audio: np.ndarray, n_samples: int) -> np.ndarray:
    """Normalize any (C, N) or (N,) audio array to contiguous float32 (2, n_samples)."""
    if audio.ndim == 1:
        audio = np.stack([audio, audio], axis=0)
    elif audio.shape[0] == 1:
        audio = np.repeat(audio, 2, axis=0)
    elif audio.shape[0] > 2:
        audio = audio[:2, :]
    audio = np.ascontiguousarray(audio, dtype=np.float32)
    if audio.shape[1] < n_samples:
        pad = np.zeros((2, n_samples - audio.shape[1]), dtype=np.float32)
        audio = np.concatenate([audio, pad], axis=1)
    elif audio.shape[1] > n_samples:
        audio = audio[:, :n_samples]
    return audio


def render_sfz(
    sfz: str,
    notes: list[dict[str, Any]],
    bpm: float,
    duration_sec: float,
    sr: int = 44100,
    cc_events: list[tuple[float, int, int]] | None = None,
    polyphony: int = 128,
    quality: int = 2,
) -> np.ndarray:
    """Render MIDI notes through an .sfz library via `sfizz_render` -> float32 (2, N) stereo array."""
    sfz_path = resolve_sfz(sfz)
    sfizz_bin = find_sfizz()
    n_samples = int(round(duration_sec * sr))
    end_beat = duration_sec * (bpm / 60.0)

    with tempfile.TemporaryDirectory(prefix="py_studio_sfz_") as tmp:
        mid_path = Path(tmp) / "part.mid"
        wav_path = Path(tmp) / "part.wav"
        write_midi(notes, bpm, mid_path, cc_events=cc_events, end_beat=end_beat)
        cmd = [
            sfizz_bin,
            "--sfz", sfz_path,
            "--midi", str(mid_path),
            "--wav", str(wav_path),
            "-s", str(sr),
            "-b", "512",
            "-q", str(quality),
            "-p", str(polyphony),
            "--use-eot",
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0 or not wav_path.exists():
            raise RuntimeError(f"sfizz_render failed ({res.returncode}): {res.stderr.strip()}")
        with AudioFile(str(wav_path)) as f:
            audio = f.read(f.frames)
    return _ensure_stereo_length(audio, n_samples)


def render_vst(
    vst: str,
    notes: list[dict[str, Any]],
    bpm: float,
    duration_sec: float,
    sr: int = 44100,
    preload_sec: float = 4.0,
    state_path: str | None = None,
    cc_events: list[tuple[float, int, int]] | None = None,
    channel: int = 0,
) -> np.ndarray:
    """Render MIDI through a VST2/VST3 plugin via DawDreamer (handles multi-out buses & macOS Cocoa preloading)."""
    import dawdreamer as daw

    vst_path = resolve_plugin(vst, kinds=("vst3", "vst"))
    n_samples = int(round(duration_sec * sr))
    engine = daw.RenderEngine(sr, 512)
    engine.set_bpm(bpm)
    proc = engine.make_plugin_processor("inst", vst_path)
    if state_path and Path(state_path).expanduser().exists():
        proc.load_state(str(Path(state_path).expanduser()))
    engine.load_graph([(proc, [])])
    if preload_sec > 0:
        _pump_macos_runloop(preload_sec)

    proc.clear_midi()
    if cc_events:
        with tempfile.TemporaryDirectory(prefix="py_studio_vst_") as tmp:
            mid_path = Path(tmp) / "part.mid"
            write_midi(notes, bpm, mid_path, cc_events=cc_events, channel=channel, end_beat=duration_sec * (bpm / 60.0))
            proc.load_midi(str(mid_path), clear_previous=True, beats=False, all_events=True)
    else:
        spb = 60.0 / bpm
        for n in notes:
            t0 = n["start_time"] * spb
            dur = max(0.015, n["duration"] * spb)
            proc.add_midi_note(int(n["pitch"]), int(n["velocity"]), t0, dur)

    engine.render(duration_sec)
    audio = engine.get_audio()
    return _ensure_stereo_length(audio, n_samples)


def render_pedalboard_instrument(
    plugin: str,
    notes: list[dict[str, Any]],
    bpm: float,
    duration_sec: float,
    sr: int = 44100,
    cc_events: list[tuple[float, int, int]] | None = None,
    state_path: str | None = None,
    params: dict[str, Any] | None = None,
) -> np.ndarray:
    """Render MIDI through a stereo VST3 or macOS AU (.component) instrument directly via Spotify Pedalboard."""
    plugin_path = resolve_plugin(plugin, kinds=("vst3", "au"))
    inst = load_plugin(plugin_path)
    if state_path and Path(state_path).expanduser().exists():
        inst.raw_state = Path(state_path).expanduser().read_bytes()
    if params:
        for k, v in params.items():
            setattr(inst, k, v)

    spb = 60.0 / bpm
    msgs: list[mido.Message] = []
    if cc_events:
        for beat, cc, val in cc_events:
            msgs.append(mido.Message("control_change", control=int(cc), value=max(0, min(127, int(val))), time=beat * spb))
    for n in notes:
        t0 = n["start_time"] * spb
        t1 = (n["start_time"] + n["duration"]) * spb
        msgs.append(mido.Message("note_on", note=int(n["pitch"]), velocity=int(n["velocity"]), time=t0))
        msgs.append(mido.Message("note_off", note=int(n["pitch"]), velocity=0, time=t1))
    msgs.sort(key=lambda m: m.time)

    audio = inst(msgs, duration=duration_sec, sample_rate=float(sr))
    return _ensure_stereo_length(audio, int(round(duration_sec * sr)))


def render_sf2(
    sf2_path: str | Path,
    notes: list[dict[str, Any]],
    bpm: float,
    duration_sec: float,
    sr: int = 44100,
    cc_events: list[tuple[float, int, int]] | None = None,
) -> np.ndarray:
    """Optional SoundFont (.sf2) fallback renderer via `fluidsynth`."""
    fs = shutil.which("fluidsynth")
    if not fs:
        raise FileNotFoundError("fluidsynth not found on PATH.")
    sf2 = Path(sf2_path).expanduser()
    if not sf2.is_file():
        raise FileNotFoundError(f"SF2 file not found: {sf2}")

    n_samples = int(round(duration_sec * sr))
    with tempfile.TemporaryDirectory(prefix="py_studio_sf2_") as tmp:
        mid_path = Path(tmp) / "part.mid"
        wav_path = Path(tmp) / "part.wav"
        write_midi(notes, bpm, mid_path, cc_events=cc_events, end_beat=duration_sec * (bpm / 60.0))
        subprocess.run(
            [fs, "-ni", "-F", str(wav_path), "-r", str(sr), str(sf2), str(mid_path)],
            check=True, capture_output=True,
        )
        with AudioFile(str(wav_path)) as f:
            audio = f.read(f.frames)
    return _ensure_stereo_length(audio, n_samples)


def apply_pan_and_gain(audio: np.ndarray, pan: float = 0.0, gain_db: float = 0.0) -> np.ndarray:
    """Constant-power stereo pan (-1.0 left .. +1.0 right) + gain in dB."""
    lin = 10.0 ** (gain_db / 20.0)
    theta = (max(-1.0, min(1.0, pan)) + 1.0) * (math.pi / 4.0)
    g_l = math.cos(theta) * math.sqrt(2.0) * lin
    g_r = math.sin(theta) * math.sqrt(2.0) * lin
    out = np.empty_like(audio, dtype=np.float32)
    out[0] = audio[0] * g_l
    out[1] = audio[1] * g_r
    return out


def measure_audio(path: str | Path) -> dict[str, float]:
    """Measure integrated LUFS, LRA, and True Peak via ffmpeg ebur128."""
    res = subprocess.run(
        ["ffmpeg", "-nostats", "-i", str(path), "-filter_complex", "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    lufs = lra = peak = float("nan")
    for line in res.stderr.splitlines():
        s = line.strip()
        if s.startswith("I:") and "LUFS" in s:
            lufs = float(s.split()[1])
        elif s.startswith("LRA:") and "LU" in s:
            lra = float(s.split()[1])
        elif s.startswith("Peak:") and "dBFS" in s:
            peak = float(s.split()[1])
    return {"lufs": lufs, "lra": lra, "peak_dbfs": peak}


def _compute_waveform_peaks(audio: np.ndarray, bins: int = 320) -> list[float]:
    """Downsample stereo audio to normalized peak amplitude envelope for dashboard visualization."""
    mono = np.max(np.abs(audio), axis=0)
    n = mono.shape[0]
    if n == 0:
        return [0.0] * bins
    chunk = max(1, n // bins)
    usable = (n // chunk) * chunk
    peaks = mono[:usable].reshape(-1, chunk).max(axis=1)
    mx = float(peaks.max()) if peaks.size else 1.0
    if mx > 1e-6:
        peaks = peaks / mx
    return [round(float(x), 3) for x in peaks[:bins]]


def _describe_board(board: Pedalboard | None) -> list[str]:
    """Produce concise human-readable FX chain badges for the Studio Dashboard."""
    if board is None:
        return []
    labels: list[str] = []
    for fx in board:
        cls = type(fx).__name__
        if cls == "HighpassFilter":
            labels.append(f"HPF {int(round(fx.cutoff_frequency_hz))}Hz")
        elif cls == "LowpassFilter":
            labels.append(f"LPF {int(round(fx.cutoff_frequency_hz))}Hz")
        elif cls == "PeakFilter":
            sign = "+" if fx.gain_db >= 0 else ""
            labels.append(f"Peak {sign}{fx.gain_db:.1f}dB @ {int(round(fx.cutoff_frequency_hz))}Hz")
        elif cls == "HighShelfFilter":
            sign = "+" if fx.gain_db >= 0 else ""
            labels.append(f"HiShelf {sign}{fx.gain_db:.1f}dB")
        elif cls == "LowShelfFilter":
            sign = "+" if fx.gain_db >= 0 else ""
            labels.append(f"LoShelf {sign}{fx.gain_db:.1f}dB")
        elif cls == "Compressor":
            labels.append(f"Comp {fx.ratio:.1f}:1")
        elif cls == "Distortion":
            labels.append(f"Tube +{fx.drive_db:.1f}dB")
        elif cls == "Chorus":
            labels.append(f"Chorus {int(round(fx.mix * 100))}%")
        elif cls == "Reverb":
            labels.append(f"Reverb {int(round(fx.room_size * 100))}%")
        elif cls == "Limiter":
            labels.append(f"Limiter {fx.threshold_db:.1f}dB")
        else:
            labels.append(cls)
    return labels


def _encode_mp3(audio: np.ndarray, sr: int, out_mp3: Path, bitrate: str = "192k") -> None:
    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="py_studio_mp3_") as tmp:
        wav_tmp = Path(tmp) / "tmp.wav"
        with AudioFile(str(wav_tmp), "w", sr, 2) as f:
            f.write(audio)
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(wav_tmp), "-c:a", "libmp3lame", "-b:a", bitrate, str(out_mp3)],
            check=True, capture_output=True,
        )


def mix_and_master(
    tracks: list[dict[str, Any]],
    out_mp3: str | Path,
    sr: int = 44100,
    room_reverb: Reverb | None = None,
    master_board: Pedalboard | None = None,
    save_wav: str | Path | None = None,
    mp3_bitrate: str = "320k",
) -> dict[str, Any]:
    """Apply per-track Pedalboard FX, pan/gain, shared room send, master chain, and encode MP3."""
    n_samples = max(t["audio"].shape[1] for t in tracks)
    dry_bus = np.zeros((2, n_samples), dtype=np.float32)
    room_bus = np.zeros((2, n_samples), dtype=np.float32)

    for tr in tracks:
        a = _ensure_stereo_length(tr["audio"], n_samples)
        board = tr.get("board")
        if board is not None:
            a = board(a, sr)
        a = apply_pan_and_gain(a, pan=tr.get("pan", 0.0), gain_db=tr.get("gain_db", 0.0))
        dry_bus += a
        send = float(tr.get("room_send", 0.0))
        if send > 0.0:
            room_bus += a * send

    if room_reverb is not None and float(np.max(np.abs(room_bus))) > 1e-6:
        mix = dry_bus + Pedalboard([room_reverb])(room_bus, sr)
    else:
        mix = dry_bus

    if master_board is None:
        master_board = Pedalboard([
            HighpassFilter(cutoff_frequency_hz=26.0),
            Compressor(threshold_db=-12.0, ratio=1.6, attack_ms=18.0, release_ms=150.0),
            Limiter(threshold_db=-1.0, release_ms=80.0),
        ])
    mastered = master_board(mix, sr)

    out_mp3 = Path(out_mp3).expanduser()
    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="py_studio_out_") as tmp:
        wav_tmp = Path(save_wav).expanduser() if save_wav else (Path(tmp) / "master.wav")
        wav_tmp.parent.mkdir(parents=True, exist_ok=True)
        with AudioFile(str(wav_tmp), "w", sr, 2) as f:
            f.write(mastered)
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(wav_tmp), "-c:a", "libmp3lame", "-b:a", mp3_bitrate, str(out_mp3)],
            check=True, capture_output=True,
        )

    stats = measure_audio(out_mp3)
    stats["duration_sec"] = n_samples / sr
    stats["path"] = str(out_mp3)
    return stats


# ============================================================================
# LIVE SESSION TRACKER (DRIVES THE STUDIO DASHBOARD UI IN REAL TIME)
# ============================================================================

TRACK_PALETTE = ["#E89B3C", "#4FB3D9", "#D95D4E", "#7DC47F", "#B68CE8", "#E6C957", "#5CC8B0", "#E379B2"]


class Session:
    """Stateful studio session that atomically publishes live progress, piano-roll MIDI,
    mixer settings, stem audio previews, pass history, and activity logs to `<project_dir>/.studio/session.json`
    so the Studio Dashboard UI updates in real time.
    """

    def __init__(
        self,
        project_dir: str | Path,
        title: str,
        bpm: float,
        time_sig: str = "4/4",
        key: str = "",
        total_beats: float = 0.0,
        sections: list[dict[str, Any]] | None = None,
        subtitle: str = "",
    ) -> None:
        self.project_dir = Path(project_dir).expanduser().resolve()
        self.studio_dir = self.project_dir / ".studio"
        self.stems_dir = self.studio_dir / "stems"
        self.state_file = self.studio_dir / "session.json"
        self.studio_dir.mkdir(parents=True, exist_ok=True)
        self.stems_dir.mkdir(parents=True, exist_ok=True)

        # Preserve prior renders/history if re-running in the same project dir
        prior_renders: list[dict[str, Any]] = []
        if self.state_file.exists():
            try:
                old = json.loads(self.state_file.read_text())
                prior_renders = old.get("renders", [])
            except Exception:
                prior_renders = []

        self._raw_audio: dict[str, np.ndarray] = {}
        self.state: dict[str, Any] = {
            "title": title,
            "subtitle": subtitle,
            "project_dir": str(self.project_dir),
            "bpm": float(bpm),
            "time_sig": time_sig,
            "key": key,
            "total_beats": float(total_beats),
            "duration_sec": float(total_beats * (60.0 / bpm)) if total_beats else 0.0,
            "status": "initializing",
            "status_detail": "Preparing studio session...",
            "updated_at": self._now(),
            "sections": sections or [],
            "tracks": [],
            "renders": prior_renders,
            "active_render": prior_renders[-1]["id"] if prior_renders else None,
            "log": [],
        }
        self.log(f"Session initialized: {title} ({bpm:.1f} BPM, {time_sig}{', ' + key if key else ''})")
        self._save()

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).astimezone().strftime("%H:%M:%S")

    def _save(self) -> None:
        self.state["updated_at"] = self._now()
        tmp = self.state_file.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self.state, indent=2))
        tmp.replace(self.state_file)

    def set_status(self, status: str, detail: str = "") -> None:
        self.state["status"] = status
        self.state["status_detail"] = detail
        if detail:
            self.log(detail)
        self._save()

    def log(self, message: str, level: str = "info") -> None:
        self.state["log"].append({"time": self._now(), "level": level, "message": message})
        if len(self.state["log"]) > 120:
            self.state["log"] = self.state["log"][-120:]

    def _find_or_create_track(self, track_id: str, name: str, engine: str, instrument: str, color: str | None = None) -> dict[str, Any]:
        for t in self.state["tracks"]:
            if t["id"] == track_id:
                t["name"] = name
                t["engine"] = engine
                t["instrument"] = instrument
                return t
        idx = len(self.state["tracks"])
        t = {
            "id": track_id,
            "name": name,
            "engine": engine,
            "instrument": instrument,
            "color": color or TRACK_PALETTE[idx % len(TRACK_PALETTE)],
            "status": "pending",
            "render_sec": None,
            "note_count": 0,
            "pitch_min": None,
            "pitch_max": None,
            "raw_peak_dbfs": None,
            "pan": 0.0,
            "gain_db": 0.0,
            "room_send": 0.0,
            "fx": [],
            "stem_url": None,
            "waveform": [],
            "notes": [],
        }
        self.state["tracks"].append(t)
        return t

    @staticmethod
    def _pack_notes(notes: list[dict[str, Any]]) -> tuple[list[list[float]], int | None, int | None]:
        if not notes:
            return [], None, None
        pitches = [int(n["pitch"]) for n in notes]
        # Compact [pitch, start_beat, dur_beat, vel] for fast JSON transfer & crisp piano-roll rendering
        packed = [
            [int(n["pitch"]), round(float(n["start_time"]), 3), round(float(n["duration"]), 3), int(n["velocity"])]
            for n in notes
        ]
        return packed, min(pitches), max(pitches)

    def _finalize_track_render(self, tr: dict[str, Any], audio: np.ndarray, elapsed: float) -> np.ndarray:
        pk = float(np.max(np.abs(audio)))
        pk_db = round(20.0 * math.log10(pk), 1) if pk > 1e-6 else -120.0
        tr["status"] = "rendered"
        tr["render_sec"] = round(elapsed, 2)
        tr["raw_peak_dbfs"] = pk_db
        tr["waveform"] = _compute_waveform_peaks(audio, bins=240)
        self._raw_audio[tr["id"]] = audio
        self.log(f"Rendered {tr['name']} ({tr['engine']}: {tr['instrument']}) in {elapsed:.2f}s · peak {pk_db} dBFS")
        self._save()
        return audio

    def render_sfz_track(
        self,
        track_id: str,
        name: str,
        sfz: str,
        notes: list[dict[str, Any]],
        duration_sec: float,
        sr: int = 44100,
        cc_events: list[tuple[float, int, int]] | None = None,
        color: str | None = None,
    ) -> np.ndarray:
        resolved = Path(resolve_sfz(sfz)).stem
        tr = self._find_or_create_track(track_id, name, "SFZ", resolved, color=color)
        packed, pmin, pmax = self._pack_notes(notes)
        tr["notes"] = packed
        tr["note_count"] = len(notes)
        tr["pitch_min"], tr["pitch_max"] = pmin, pmax
        tr["status"] = "rendering"
        self.state["duration_sec"] = max(self.state["duration_sec"], duration_sec)
        self.set_status("rendering", f"Rendering {name} ({resolved}) via sfizz...")
        t0 = time.time()
        audio = render_sfz(sfz, notes, bpm=self.state["bpm"], duration_sec=duration_sec, sr=sr, cc_events=cc_events)
        return self._finalize_track_render(tr, audio, time.time() - t0)

    def render_vst_track(
        self,
        track_id: str,
        name: str,
        vst: str,
        notes: list[dict[str, Any]],
        duration_sec: float,
        sr: int = 44100,
        preload_sec: float = 4.0,
        state_path: str | None = None,
        cc_events: list[tuple[float, int, int]] | None = None,
        color: str | None = None,
    ) -> np.ndarray:
        resolved = Path(resolve_plugin(vst, kinds=("vst3", "vst"))).stem
        tr = self._find_or_create_track(track_id, name, "VST", resolved, color=color)
        packed, pmin, pmax = self._pack_notes(notes)
        tr["notes"] = packed
        tr["note_count"] = len(notes)
        tr["pitch_min"], tr["pitch_max"] = pmin, pmax
        tr["status"] = "rendering"
        self.state["duration_sec"] = max(self.state["duration_sec"], duration_sec)
        self.set_status("rendering", f"Rendering {name} ({resolved}) via DawDreamer...")
        t0 = time.time()
        audio = render_vst(
            vst, notes, bpm=self.state["bpm"], duration_sec=duration_sec, sr=sr,
            preload_sec=preload_sec, state_path=state_path, cc_events=cc_events,
        )
        return self._finalize_track_render(tr, audio, time.time() - t0)

    def add_audio_track(
        self,
        track_id: str,
        name: str,
        audio: np.ndarray,
        sr: int = 44100,
        engine: str = "SYNTH",
        instrument: str = "Procedural",
        notes: list[dict[str, Any]] | None = None,
        color: str | None = None,
    ) -> np.ndarray:
        """Register custom/procedural NumPy audio (e.g. synth pads, percussion, WAV) with the Session
        so it appears in the dashboard and gets automatic playable stem export on `mix_and_master()`.
        """
        tr = self._find_or_create_track(track_id, name, engine, instrument, color=color)
        if notes:
            packed, pmin, pmax = self._pack_notes(notes)
            tr["notes"] = packed
            tr["note_count"] = len(notes)
            tr["pitch_min"], tr["pitch_max"] = pmin, pmax
        dur_sec = audio.shape[1] / float(sr) if audio.ndim == 2 else audio.shape[0] / float(sr)
        self.state["duration_sec"] = max(self.state["duration_sec"], dur_sec)
        return self._finalize_track_render(tr, _ensure_stereo_length(audio, audio.shape[-1]), 0.0)

    def mix_and_master(
        self,
        track_specs: list[dict[str, Any]],
        out_mp3: str | Path,
        label: str = "Master",
        notes_summary: str = "",
        sr: int = 44100,
        room_reverb: Reverb | None = None,
        master_board: Pedalboard | None = None,
        save_wav: str | Path | None = None,
        export_stems: bool = True,
    ) -> dict[str, Any]:
        """Mix & master tracked stems, export playable solo/live-mix stems (default True), and update session.json."""
        self.set_status("mixing", f"Mixing & mastering '{label}' via Pedalboard...")
        t0 = time.time()

        # Prepare mixer metadata & export processed playable stems for Solo & Live Stem Mix in the UI
        n_samples = max(t["audio"].shape[1] for t in track_specs)
        for spec in track_specs:
            tid = spec.get("id") or spec["name"].lower().replace(" ", "_")
            matched = None
            for tr in self.state["tracks"]:
                if tr["id"] == tid or tr["name"] == spec["name"]:
                    matched = tr
                    break
            if matched is None:
                matched = self._find_or_create_track(
                    tid, spec["name"], spec.get("engine", "AUDIO"), spec.get("instrument", spec["name"]),
                    color=spec.get("color"),
                )
                matched["status"] = "rendered"
            matched["pan"] = round(float(spec.get("pan", 0.0)), 2)
            matched["gain_db"] = round(float(spec.get("gain_db", 0.0)), 1)
            matched["room_send"] = round(float(spec.get("room_send", 0.0)), 2)
            matched["fx"] = _describe_board(spec.get("board"))
            if export_stems:
                a = _ensure_stereo_length(spec["audio"], n_samples)
                if spec.get("board") is not None:
                    a = spec["board"](a, sr)
                a = apply_pan_and_gain(a, pan=matched["pan"], gain_db=matched["gain_db"])
                stem_file = self.stems_dir / f"{matched['id']}.mp3"
                _encode_mp3(a, sr, stem_file, bitrate="160k")
                matched["stem_url"] = f"/audio/.studio/stems/{matched['id']}.mp3"
                matched["waveform"] = _compute_waveform_peaks(a, bins=240)

        stats = mix_and_master(
            track_specs, out_mp3=out_mp3, sr=sr, room_reverb=room_reverb,
            master_board=master_board, save_wav=save_wav,
        )
        out_path = Path(out_mp3).expanduser().resolve()
        try:
            rel_audio = str(out_path.relative_to(self.project_dir))
            audio_url = f"/audio/{rel_audio}"
        except ValueError:
            audio_url = f"/abs-audio?path={out_path}"

        # Compute master waveform peaks from the encoded file
        with AudioFile(str(out_path)) as f:
            master_wave = _compute_waveform_peaks(f.read(f.frames), bins=360)

        render_id = f"render_{len(self.state['renders']) + 1}_{int(time.time())}"
        # Replace existing entry if same path & label so repeated runs stay tidy
        self.state["renders"] = [
            r for r in self.state["renders"] if not (r["label"] == label and r["path"] == str(out_path))
        ]
        entry = {
            "id": render_id,
            "label": label,
            "notes": notes_summary,
            "time": self._now(),
            "path": str(out_path),
            "audio_url": audio_url,
            "duration_sec": round(float(stats["duration_sec"]), 2),
            "lufs": round(float(stats["lufs"]), 1),
            "lra": round(float(stats["lra"]), 1),
            "peak_dbfs": round(float(stats["peak_dbfs"]), 1),
            "master_fx": _describe_board(master_board),
            "waveform": master_wave,
        }
        self.state["renders"].append(entry)
        self.state["active_render"] = render_id
        self.state["duration_sec"] = entry["duration_sec"]
        self.set_status(
            "ready",
            f"Finished '{label}' in {time.time()-t0:.1f}s · {entry['lufs']} LUFS · LRA {entry['lra']} LU · Peak {entry['peak_dbfs']} dBFS",
        )
        return stats
