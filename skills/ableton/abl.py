"""Tiny client + note helpers for the AbletonMCP Remote Script (localhost:9877).

Times are in beats (4 per bar). Pitches are MIDI numbers (C3 = 60 in Live).

    import sys; sys.path.insert(0, "/Users/jarred/.claude/skills/ableton"); from abl import *
    clip(5, 2, 16, "Chorus", hold([[60,63,67]], 4, 16))
    place(5, 2, 64)
"""
import json, socket

# --- transport -------------------------------------------------------------

def cmd(type_, **params):
    """Send one command to the Remote Script; return result or raise on error."""
    # ponytail: one connection per command, fine for hundreds of calls; pool if it gets slow
    with socket.create_connection(("localhost", 9877), timeout=30) as s:
        s.sendall(json.dumps({"type": type_, "params": params}).encode())
        buf = b""
        while True:
            chunk = s.recv(65536)
            if not chunk:
                break
            buf += chunk
            try:
                r = json.loads(buf.decode())
                break
            except ValueError:
                continue
    if r.get("status") != "success":
        raise RuntimeError(f"{type_}: {r.get('message', r)}")
    return r.get("result")

# --- notes (pure) ----------------------------------------------------------

def N(pitch, start, dur, vel=100):
    return {"pitch": int(pitch), "start_time": round(start, 4), "duration": dur,
            "velocity": int(max(1, min(127, vel))), "mute": False}

def seq(items, offset=0, vel=100, gap=0.05):
    """[(pitch, start, dur[, vel]), ...] -> notes. gap shortens notes so repeats retrigger."""
    return [N(p, s + offset, d - gap, rest[0] if rest else vel) for p, s, d, *rest in items]

def hold(chords, beats_each, total=None, vel=90, start=0):
    """Block chords, each held beats_each. Cycles through chords until total beats."""
    total = total or beats_each * len(chords)
    out, t, i = [], start, 0
    while t < start + total - 1e-9:
        out += [N(p, t, beats_each - 0.05, vel) for p in chords[i % len(chords)]]
        t += beats_each; i += 1
    return out

def arp(tones, start, beats, step=0.25, vel=80, accent=20, ramp_to=None):
    """Cycle tones on a grid. ramp_to: velocity at the end (linear ramp from vel)."""
    n = int(round(beats / step))
    out = []
    for i in range(n):
        v = vel if ramp_to is None else vel + (ramp_to - vel) * i / max(1, n - 1)
        out.append(N(tones[i % len(tones)], start + i * step, step * 0.8, v + (accent if i % len(tones) == 0 else 0)))
    return out

def grid(pitch, hits, bars=1, vel=100, dur=0.25, start=0, bar_len=4):
    """Drum-style: same beat positions every bar. hits = [0, 1, 2.5, ...] within a bar."""
    return [N(pitch, start + b * bar_len + h, dur, vel) for b in range(bars) for h in hits]

def shift(notes, beats=0, semis=0, vel_scale=1.0):
    return [{**n, "start_time": round(n["start_time"] + beats, 4), "pitch": n["pitch"] + semis,
             "velocity": int(max(1, min(127, n["velocity"] * vel_scale)))} for n in notes]

# --- Live actions ----------------------------------------------------------

def clip(track, slot, length, name, notes, replace=True):
    """Create (or replace) a session clip and fill it."""
    if replace:
        try: cmd("delete_clip", track_index=track, clip_index=slot)
        except RuntimeError: pass  # slot was empty
    cmd("create_clip", track_index=track, clip_index=slot, length=length)
    cmd("set_clip_name", track_index=track, clip_index=slot, name=name)
    return cmd("add_notes_to_clip", track_index=track, clip_index=slot, notes=notes)

def rewrite(track, slot, notes):
    """Replace a clip's notes, keeping the clip (length, name)."""
    cmd("clear_notes_from_clip", track_index=track, clip_index=slot)
    return cmd("add_notes_to_clip", track_index=track, clip_index=slot, notes=notes)

def place(track, slot, *beats):
    """Copy a session clip into the arrangement at each beat (overwrites what's there)."""
    for b in beats:
        cmd("duplicate_session_clip_to_arrangement", track_index=track, clip_index=slot, destination_time=b)

def arr(track):
    """Arrangement clips on a track as (name, start, end)."""
    return [(c["name"], c["start_time"], c["end_time"]) for c in cmd("get_arrangement_clips", track_index=track)["clips"]]

def tracks():
    """(index, name, [clip names by slot]) for every track."""
    n = cmd("get_session_info")["track_count"]
    out = []
    for i in range(n):
        t = cmd("get_track_info", track_index=i)
        out.append((i, t["name"], [s["clip"]["name"] if s["has_clip"] else None for s in t["clip_slots"]]))
    return out

def browse(path, *keywords):
    """Browser items at path, optionally filtered by case-insensitive keywords."""
    items = cmd("get_browser_items_at_path", path=path)["items"]
    return [(i["name"], i["uri"]) for i in items
            if not keywords or any(k.lower() in i["name"].lower() for k in keywords)]

if __name__ == "__main__":
    # self-check of the pure helpers (no Live needed)
    assert N(60, 0, 1, 200)["velocity"] == 127
    assert len(hold([[60, 64], [62, 65]], 4, 16)) == 8
    a = arp([60, 67], 0, 2, step=0.5, vel=60, accent=0, ramp_to=90)
    assert [n["velocity"] for n in a] == [60, 70, 80, 90] and a[1]["pitch"] == 67
    assert [n["start_time"] for n in grid(36, [0, 2], bars=2)] == [0, 2, 4, 6]
    assert shift([N(60, 1, 1)], 4, 12)[0] == N(72, 5, 1)
    print("ok")
