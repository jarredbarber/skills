#!/usr/bin/env python3
"""Autonomous audio bouncing from Ableton Live on macOS.

Two modes:
  1. `export` (fast offline, ~10-30x real-time, supports Main or single track stems):
     Drives Live 12's Export Audio/Video dialog via macOS Accessibility (inspired by
     adamjmurray/producer-pal render.mjs). Exports full Arrangement (Select All).
  2. `tap` (silent real-time 1x, zero UI focus stealing, works for any exact bar range):
     Uses macOS 14.2+ CoreAudio Process Tap (`tap_capture.swift`) + AbletonMCP transport.
     Mutes Live's speaker output while capturing bit-exact stereo float32 audio.

CLI examples:
  python3 bounce.py --out full.mp3                            # fast offline full export
  python3 bounce.py --out bass.mp3 --track "Analog Bass"      # fast offline single stem
  python3 bounce.py --start-bar 33 --bars 8 --out peak1.mp3   # silent bar-range tap
  python3 bounce.py --mode tap --bars 8 --unmute --out c.wav  # audible tap to WAV

Python usage:
  from bounce import bounce_export, bounce_tap
  bounce_export("/tmp/song.mp3")
  bounce_tap("/tmp/loop.mp3", start_beat=128, beats=32)
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)
from abl import cmd

TAP_SRC = os.path.join(SCRIPT_DIR, "tap_capture.swift")
CACHE_DIR = os.path.join(os.path.expanduser("~"), ".cache", "ableton-skill")
TAP_BIN = os.path.join(CACHE_DIR, "tap_capture")


# --- shared helpers ----------------------------------------------------------

def _ensure_tap_binary():
    os.makedirs(CACHE_DIR, exist_ok=True)
    need_build = (
        not os.path.exists(TAP_BIN)
        or os.path.getmtime(TAP_SRC) > os.path.getmtime(TAP_BIN)
    )
    if need_build:
        subprocess.run(["swiftc", "-O", TAP_SRC, "-o", TAP_BIN], check=True)
    return TAP_BIN


def _find_live_pid():
    out = subprocess.check_output(["pgrep", "-x", "Live"]).decode().strip().splitlines()
    if not out:
        raise RuntimeError("Ableton Live process ('Live') not found.")
    return out[0]


def _as_str(s: str) -> str:
    """Quote a string safely for AppleScript."""
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _as_list(items) -> str:
    return "{" + ", ".join(_as_str(x) for x in items) + "}"


def measure_audio(path: str):
    """Return (duration_s, integrated_lufs, true_peak_dbfs) if ffmpeg is available."""
    if not shutil.which("ffmpeg"):
        return None
    p = subprocess.run(
        ["ffmpeg", "-i", path, "-af", "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    txt = p.stderr
    m_i = re.search(r"Integrated loudness:\s*\n\s*I:\s*([-\d.]+)\s*LUFS", txt)
    m_pk = re.search(r"True peak:\s*\n\s*Peak:\s*([-\d.]+)\s*dBFS", txt)
    m_dur = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", txt)
    dur = None
    if m_dur:
        dur = int(m_dur.group(1)) * 3600 + int(m_dur.group(2)) * 60 + float(m_dur.group(3))
    return {
        "duration_s": dur,
        "lufs": float(m_i.group(1)) if m_i else None,
        "true_peak_dbfs": float(m_pk.group(1)) if m_pk else None,
    }


# --- Mode 1: Fast Offline Export (Live 12 Export Audio/Video via AppleScript) -

def _build_export_applescript(track: str, out_dir: str, want_mp3: bool, with_returns: bool) -> str:
    returns = "Include Return and Main Effects"
    off_list = [
        "Render as Loop",
        "Convert to Mono",
        "Normalize",
        "Create Analysis File",
        "Create Video with Rendered Audio",
    ]
    on_list = []
    if want_mp3:
        off_list.append("Encode PCM")
        on_list.append("Encode MP3")
    else:
        off_list.append("Encode MP3")
        on_list.append("Encode PCM")
    if with_returns:
        on_list.append(returns)
    else:
        off_list.append(returns)

    return f'''
tell application "System Events"
  tell process "Live"
    set frontmost to true
    delay 0.3
    -- Dismiss any stale Export dialog first
    repeat 4 times
      set isOpen to false
      repeat with w in windows
        if name of w contains "Export" then set isOpen to true
      end repeat
      if isOpen then
        key code 53
        delay 0.3
      else
        exit repeat
      end if
    end repeat
    -- Focus Arrangement (Option+2) and Select All (Cmd+A)
    keystroke "2" using option down
    delay 0.3
    keystroke "a" using command down
    delay 0.3
    -- Open Export Audio/Video (Shift+Cmd+R)
    keystroke "r" using {{command down, shift down}}
    set appeared to false
    repeat 40 times
      if (exists (first window whose name contains "Export")) then
        set appeared to true
        exit repeat
      end if
      delay 0.25
    end repeat
    if not appeared then error "Export dialog did not appear"
    set frontmost to true
    delay 0.5

    -- Locate Rendered Track Chooser directly in group 1
    set trackPop to missing value
    repeat 20 times
      try
        repeat with p in (pop up buttons of group 1 of (first window whose name contains "Export"))
          if (description of p is "Rendered Track Chooser") then set trackPop to p
        end repeat
      end try
      if trackPop is not missing value then exit repeat
      delay 0.3
    end repeat
    if trackPop is missing value then error "Rendered Track Chooser not found"

    -- Set Rendered Track via click + type-to-select + Return (with retry)
    repeat 4 times
      if (value of trackPop as text) is {_as_str(track)} then exit repeat
      click trackPop
      delay 0.6
      keystroke {_as_str(track)}
      delay 0.5
      keystroke return
      delay 0.5
    end repeat
    if (value of trackPop as text) is not {_as_str(track)} then error "Could not set Rendered Track to " & {_as_str(track)}

    -- Force every toggle idempotently and find Export button
    set offList to {_as_list(off_list)}
    set onList to {_as_list(on_list)}
    set exportBtn to missing value
    repeat with b in (buttons of group 1 of (first window whose name contains "Export"))
      try
        set d to description of b
        if offList contains d then
          if (value of b as text) is "On" then click b
        else if onList contains d then
          if (value of b as text) is "Off" then click b
        else if d is "Export" then
          set exportBtn to b
        end if
      end try
    end repeat
    delay 0.2

    if exportBtn is missing value then error "Export button not found"
    click exportBtn

    -- Drive macOS Save panel into fresh temp directory via Cmd+Shift+G
    set panel to missing value
    repeat 60 times
      repeat with w in windows
        if name of w is "Save" then set panel to w
      end repeat
      if panel is not missing value then exit repeat
      delay 0.25
    end repeat
    if panel is missing value then error "Save panel did not appear"
    delay 0.5
    keystroke "g" using {{command down, shift down}}
    delay 0.7
    keystroke {_as_str(out_dir)}
    delay 0.5
    keystroke return
    delay 0.7
    keystroke return
  end tell
end tell
return "ok"
'''


def _poll_for_render(tmp_dir: str, exts, timeout_s: float = 300.0) -> str:
    deadline = time.time() + timeout_s
    last_size = -1
    stable_ticks = 0
    while time.time() < deadline:
        matches = [
            f for f in os.listdir(tmp_dir)
            if any(f.lower().endswith(e) for e in exts)
        ]
        if matches:
            fp = os.path.join(tmp_dir, matches[0])
            sz = os.path.getsize(fp)
            if sz > 0 and sz == last_size:
                stable_ticks += 1
                if stable_ticks >= 2:
                    return fp
            else:
                stable_ticks = 0
                last_size = sz
        time.sleep(0.5)
    raise TimeoutError(f"Timed out waiting for exported audio ({exts}) in {tmp_dir}")


def bounce_export(out_path: str, track: str = "Main", with_returns: bool = False, timeout_s: float = 300.0) -> str:
    """Fast offline Arrangement export via Live 12 Export Audio/Video (requires Accessibility)."""
    cmd("stop_playback")
    want_mp3 = out_path.lower().endswith(".mp3")
    exts = (".mp3",) if want_mp3 else (".wav", ".aif", ".aiff", ".flac")
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)

    tmp_dir = tempfile.mkdtemp(prefix="ableton_export_")
    try:
        script = _build_export_applescript(track=track, out_dir=tmp_dir, want_mp3=want_mp3, with_returns=with_returns)
        res = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"Export AppleScript failed: {res.stderr.strip()}")
        rendered = _poll_for_render(tmp_dir, exts, timeout_s=timeout_s)
        if not want_mp3 and out_path.lower().endswith(".wav") and not rendered.lower().endswith(".wav"):
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", rendered, out_path], check=True)
        else:
            shutil.move(rendered, out_path)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
    return out_path


# --- Mode 2: Silent Real-Time CoreAudio Process Tap --------------------------

def bounce_tap(
    out_path: str,
    start_beat: float = 0.0,
    beats: float = 32.0,
    tail_sec: float = 0.4,
    mute: bool = True,
) -> str:
    """Silent real-time digital capture of any exact Arrangement bar range via CoreAudio Process Tap."""
    tap_bin = _ensure_tap_binary()
    info = cmd("get_session_info")
    tempo = float(info["tempo"])
    music_sec = beats * 60.0 / tempo
    # Extra lead allowance if seeking past beat 0 (trimmed out cleanly afterward)
    seek_pad = 1.2 if start_beat > 0 else 0.0
    total_cap_sec = music_sec + tail_sec + seek_pad
    pid = _find_live_pid()

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    raw_wav = tempfile.mktemp(suffix=".wav")

    cmd("stop_playback")
    cmd("switch_to_arrangement_view")

    tap_args = [tap_bin, pid, f"{total_cap_sec:.3f}", raw_wav]
    if mute:
        tap_args.append("mute")

    proc = subprocess.Popen(tap_args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    trim_lead = 0.0
    try:
        for line in proc.stdout:
            if "RECORDING_STARTED" in line:
                t_start = time.monotonic()
                cmd("start_playback")
                if start_beat > 0:
                    cmd("set_current_song_time", time=float(start_beat))
                    # Trim the brief Bar-1 blip before Live jumped to start_beat
                    trim_lead = max(0.0, time.monotonic() - t_start + 0.04)
                break
        rest_out, err = proc.communicate(timeout=total_cap_sec + 15)
        if proc.returncode != 0:
            raise RuntimeError(f"tap_capture failed ({proc.returncode}): {err.strip()}")
    finally:
        cmd("stop_playback")

    try:
        is_mp3 = out_path.lower().endswith(".mp3")
        ff_cmd = ["ffmpeg", "-y", "-v", "error"]
        if trim_lead > 0.01:
            ff_cmd += ["-ss", f"{trim_lead:.3f}"]
        ff_cmd += ["-i", raw_wav, "-t", f"{music_sec + tail_sec:.3f}"]
        if is_mp3:
            ff_cmd += ["-b:a", "320k", out_path]
        else:
            ff_cmd += ["-c:a", "pcm_s24le", out_path]
        subprocess.run(ff_cmd, check=True)
    finally:
        if os.path.exists(raw_wav):
            os.remove(raw_wav)

    return out_path


# --- CLI entrypoint ----------------------------------------------------------

def main():
    p = argparse.ArgumentParser(description="Bounce audio autonomously from Ableton Live.")
    p.add_argument("--out", required=True, help="Output .mp3 or .wav file path")
    p.add_argument("--mode", choices=["auto", "export", "tap"], default="auto",
                   help="auto (default): export for full/stem, tap for specific bar range")
    p.add_argument("--track", default="Main", help="Export mode: 'Main' or track name")
    p.add_argument("--with-returns", action="store_true", help="Export mode: include return/main FX on stems")
    p.add_argument("--start-bar", type=float, default=None, help="Tap mode: 1-indexed start bar (4/4)")
    p.add_argument("--start-beat", type=float, default=None, help="Tap mode: 0-indexed start beat")
    p.add_argument("--bars", type=float, default=None, help="Tap mode: bars to capture")
    p.add_argument("--beats", type=float, default=None, help="Tap mode: beats to capture")
    p.add_argument("--tail", type=float, default=0.4, help="Tap mode: extra reverb tail seconds")
    p.add_argument("--unmute", action="store_true", help="Tap mode: keep Live audible on speakers")
    args = p.parse_args()

    has_range = any(x is not None for x in (args.start_bar, args.start_beat, args.bars, args.beats))
    mode = args.mode
    if mode == "auto":
        mode = "tap" if (has_range and args.track == "Main") else "export"

    t0 = time.monotonic()
    if mode == "export":
        out = bounce_export(args.out, track=args.track, with_returns=args.with_returns)
    else:
        start_beat = args.start_beat if args.start_beat is not None else ((args.start_bar or 1.0) - 1.0) * 4.0
        beats = args.beats if args.beats is not None else (args.bars or 8.0) * 4.0
        out = bounce_tap(args.out, start_beat=start_beat, beats=beats, tail_sec=args.tail, mute=not args.unmute)
    elapsed = time.monotonic() - t0

    stats = measure_audio(out)
    stat_str = ""
    if stats:
        d = f"{stats['duration_s']:.2f}s" if stats["duration_s"] is not None else "?"
        lufs = f"{stats['lufs']:.1f} LUFS" if stats["lufs"] is not None else "?"
        pk = f"{stats['true_peak_dbfs']:.1f} dBFS" if stats["true_peak_dbfs"] is not None else "?"
        stat_str = f" | audio={d}, {lufs}, peak={pk}"
    print(f"OK [{mode}] {out} (took {elapsed:.1f}s{stat_str})")


if __name__ == "__main__":
    main()
