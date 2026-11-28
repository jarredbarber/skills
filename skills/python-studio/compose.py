"""compose.py: Pure functional musical combinator library layered on top of studio.py.

Every generator and combinator returns a `Part` — a `list[dict]` of standard note dicts
(`{"pitch", "start_time", "duration", "velocity"}`) compatible with `studio.py` (`render_sfz`,
`render_vst`, `write_midi`, `Session`) and `ableton/abl.py`.

Zero dependencies beyond the Python standard library. Supports both pure functional style
and immutable fluent method chaining:

    from compose import P, chord, voice_lead, hold, arp, melody, grid, cat, layer, sustain_pedal

    prog = voice_lead(["Dm9", "Bbmaj7", "Gm9", "A7sus4"], center=60)
    piano = (
        hold(prog, beats_each=4, vel=68)
        .strum(0.03, vel_tilt=6)
        .repeat(4, span=16)
        .crescendo(0.85, 1.12)
        .humanize(timing=0.014, vel=3, seed=1)
    )
    drums = (
        grid("F#2", "x.ox.ox.", bars=4, vel=82)
        | grid("C2",  "x...o...", bars=4, vel=94)
        | grid("D2",  "..x...x.", bars=4, vel=88)
    ).swing(0.60).humanize(timing=0.01, vel=5, seed=2)
"""
from __future__ import annotations

import math
import random
import re
from typing import Any, Callable, Iterable, Sequence

Note = dict[str, Any]
CCEvent = tuple[float, int, int]
PitchLike = int | str


# ============================================================================
# PITCHES, SCALES & CHORDS
# ============================================================================

_NOTE_OFFSETS = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_PITCH_RE = re.compile(r"^([A-Ga-g])([#b♯♭]?)(-?\d+)$")

SCALES: dict[str, tuple[int, ...]] = {
    "major":            (0, 2, 4, 5, 7, 9, 11),
    "ionian":           (0, 2, 4, 5, 7, 9, 11),
    "minor":            (0, 2, 3, 5, 7, 8, 10),
    "aeolian":          (0, 2, 3, 5, 7, 8, 10),
    "dorian":           (0, 2, 3, 5, 7, 9, 10),
    "phrygian":         (0, 1, 3, 5, 7, 8, 10),
    "lydian":           (0, 2, 4, 6, 7, 9, 11),
    "mixolydian":       (0, 2, 4, 5, 7, 9, 10),
    "locrian":          (0, 1, 3, 5, 6, 8, 10),
    "harmonic_minor":   (0, 2, 3, 5, 7, 8, 11),
    "melodic_minor":    (0, 2, 3, 5, 7, 9, 11),
    "pentatonic":       (0, 2, 4, 7, 9),
    "minor_pentatonic": (0, 3, 5, 7, 10),
    "blues":            (0, 3, 5, 6, 7, 10),
    "whole_tone":       (0, 2, 4, 6, 8, 10),
    "diminished":       (0, 2, 3, 5, 6, 8, 9, 11),
    "ethio_tizita":     (0, 2, 4, 7, 9),
    "ethio_tizita_min": (0, 2, 3, 7, 8),
    "ethio_bati":       (0, 4, 5, 7, 11),
    "ethio_bati_min":   (0, 3, 5, 7, 10),
    "ethio_ambassel":   (0, 1, 5, 7, 8),
}

_CHORD_INTERVALS: dict[str, tuple[int, ...]] = {
    "":         (0, 4, 7),
    "maj":      (0, 4, 7),
    "m":        (0, 3, 7),
    "min":      (0, 3, 7),
    "dim":      (0, 3, 6),
    "aug":      (0, 4, 8),
    "+":        (0, 4, 8),
    "sus2":     (0, 2, 7),
    "sus4":     (0, 5, 7),
    "sus":      (0, 5, 7),
    "5":        (0, 7),
    "6":        (0, 4, 7, 9),
    "m6":       (0, 3, 7, 9),
    "6/9":      (0, 4, 7, 9, 14),
    "m6/9":     (0, 3, 7, 9, 14),
    "add9":     (0, 4, 7, 14),
    "madd9":    (0, 3, 7, 14),
    "7":        (0, 4, 7, 10),
    "maj7":     (0, 4, 7, 11),
    "M7":       (0, 4, 7, 11),
    "m7":       (0, 3, 7, 10),
    "min7":     (0, 3, 7, 10),
    "mMaj7":    (0, 3, 7, 11),
    "dim7":     (0, 3, 6, 9),
    "m7b5":     (0, 3, 6, 10),
    "ø7":       (0, 3, 6, 10),
    "7sus4":    (0, 5, 7, 10),
    "7sus":     (0, 5, 7, 10),
    "9":        (0, 4, 7, 10, 14),
    "maj9":     (0, 4, 7, 11, 14),
    "M9":       (0, 4, 7, 11, 14),
    "m9":       (0, 3, 7, 10, 14),
    "min9":     (0, 3, 7, 10, 14),
    "9sus4":    (0, 5, 7, 10, 14),
    "7b9":      (0, 4, 7, 10, 13),
    "7#9":      (0, 4, 7, 10, 15),
    "7#11":     (0, 4, 7, 10, 18),
    "7alt":     (0, 4, 8, 10, 13, 15),
    "maj7#11":  (0, 4, 7, 11, 14, 18),
    "11":       (0, 4, 7, 10, 14, 17),
    "m11":      (0, 3, 7, 10, 14, 17),
    "13":       (0, 4, 7, 10, 14, 21),
    "maj13":    (0, 4, 7, 11, 14, 21),
    "m13":      (0, 3, 7, 10, 14, 21),
    "13sus4":   (0, 5, 7, 10, 14, 21),
}

_CHORD_RE = re.compile(r"^([A-G])([#b♯♭]?)([^/]*)(?:/([A-G][#b♯♭]?))?$")


def P(pitch: PitchLike) -> int:
    """Resolve MIDI int or note name ('C4'=60, 'Bb3'=58, 'F#5'=78) -> int."""
    if isinstance(pitch, (int, float)):
        return int(round(pitch))
    m = _PITCH_RE.match(pitch.strip())
    if not m:
        raise ValueError(f"Invalid pitch specifier: {pitch!r}")
    letter, acc, oct_str = m.groups()
    semi = _NOTE_OFFSETS[letter.upper()]
    if acc in ("#", "♯"):
        semi += 1
    elif acc in ("b", "♭"):
        semi -= 1
    return (int(oct_str) + 1) * 12 + semi


def _pc(name: str) -> int:
    letter = name[0].upper()
    semi = _NOTE_OFFSETS[letter]
    if len(name) > 1:
        if name[1] in ("#", "♯"):
            semi += 1
        elif name[1] in ("b", "♭"):
            semi -= 1
    return semi % 12


def scale(root: PitchLike, mode: str = "major", octaves: int = 1) -> list[int]:
    """Return sorted MIDI pitches for `mode` starting at `root` (e.g. scale('D4', 'dorian', 2))."""
    key = mode.lower().replace(" ", "_").replace("-", "_")
    if key not in SCALES:
        raise ValueError(f"Unknown scale mode {mode!r}. Options: {sorted(SCALES)}")
    r = P(root)
    return [r + 12 * o + iv for o in range(octaves) for iv in SCALES[key]]


def chord(
    symbol: str | Sequence[PitchLike],
    octave: int = 4,
    inversion: int = 0,
    drop2: bool = False,
) -> list[int]:
    """Parse a chord symbol ('Dm9', 'Bbmaj7', 'C/E', 'A7sus4', 'F#m7b5') into sorted MIDI pitches."""
    if not isinstance(symbol, str):
        return [P(x) for x in symbol]
    m = _CHORD_RE.match(symbol.strip())
    if not m:
        raise ValueError(f"Invalid chord symbol: {symbol!r}")
    letter, acc, qual, slash = m.groups()
    if qual not in _CHORD_INTERVALS:
        raise ValueError(f"Unknown chord quality {qual!r} in {symbol!r}")
    root_midi = (octave + 1) * 12 + _pc(letter + acc)
    notes = [root_midi + iv for iv in _CHORD_INTERVALS[qual]]

    for _ in range(max(0, inversion)):
        notes.append(notes.pop(0) + 12)
    for _ in range(max(0, -inversion)):
        notes.insert(0, notes.pop() - 12)
    notes.sort()

    if drop2 and len(notes) >= 4:
        notes[-2] -= 12
        notes.sort()

    if slash:
        bass_pc = _pc(slash)
        low = notes[0]
        bass = low - ((low - bass_pc) % 12)
        if bass == low:
            bass -= 12
        notes = [bass] + [n for n in notes if n != bass]

    return notes


def voice_lead(
    chords: Sequence[str | Sequence[PitchLike]],
    center: PitchLike = 60,
    octave: int = 4,
    drop2: bool = False,
) -> list[list[int]]:
    """Voice-lead a sequence of chords to minimize total pitch movement around `center`."""
    c_mid = P(center)
    voicings: list[list[int]] = []
    prev_center = float(c_mid)

    for idx, ch in enumerate(chords):
        base = chord(ch, octave=octave, drop2=drop2) if isinstance(ch, str) else sorted(P(x) for x in ch)
        # Try inversions & octave shifts near prev_center
        best = base
        best_cost = float("inf")
        n = len(base)
        for oct_shift in (-12, 0, 12):
            for inv in range(n):
                cand = base[inv:] + [x + 12 for x in base[:inv]]
                cand = [x + oct_shift for x in cand]
                avg = sum(cand) / n
                if idx == 0:
                    cost = abs(avg - c_mid)
                else:
                    prev = voicings[-1]
                    # Compare nearest-voice movement + gentle gravity toward center
                    move = sum(min(abs(x - y) for y in prev) for x in cand) / n
                    cost = move + 0.25 * abs(avg - c_mid)
                if cost < best_cost:
                    best_cost = cost
                    best = cand
        voicings.append(sorted(best))
        prev_center = sum(best) / len(best)
    return voicings


# ============================================================================
# IMMUTABLE FLUENT PART CONTAINER (IS A `list[dict]`)
# ============================================================================

class Part(list):
    """Immutable-by-convention `list[dict]` of note dicts with fluent combinator methods.

    Because `Part` subclasses `list`, it drops directly into `render_sfz`, `render_vst`,
    `write_midi`, `session.render_*_track`, and `ableton/abl.py` without conversion.
    """

    def __add__(self, other: Iterable[Note]) -> Part:
        return Part(list.__add__(self, list(other)))

    def __radd__(self, other: Iterable[Note]) -> Part:
        return Part(list(other) + list(self))

    def __or__(self, other: Iterable[Note]) -> Part:
        """`a | b` layers two parts in parallel (sorted by time & pitch)."""
        return layer(self, other)

    # Fluent combinator methods (all return a new Part, never mutating self)
    def shift(self, beats: float = 0.0, semis: int = 0, vel_scale: float = 1.0, vel_add: int = 0) -> Part:
        return shift(self, beats=beats, semis=semis, vel_scale=vel_scale, vel_add=vel_add)

    def at(self, beats: float) -> Part:
        return shift(self, beats=beats)

    def transpose(self, semis: int) -> Part:
        return shift(self, semis=semis)

    def gain(self, vel_scale: float) -> Part:
        return shift(self, vel_scale=vel_scale)

    def repeat(self, times: int, span: float | None = None) -> Part:
        return repeat(self, times=times, span=span)

    def slice(self, start: float, end: float, rebase: bool = False) -> Part:
        return slice_beats(self, start=start, end=end, rebase=rebase)

    def swing(self, amount: float = 0.58, grid_step: float = 0.5) -> Part:
        return swing(self, amount=amount, grid_step=grid_step)

    def humanize(self, timing: float = 0.014, vel: int = 4, dur: float = 0.0, seed: int = 0) -> Part:
        return humanize(self, timing=timing, vel=vel, dur=dur, seed=seed)

    def strum(self, spread: float = 0.025, direction: str = "up", vel_tilt: int = 0) -> Part:
        return strum(self, spread=spread, direction=direction, vel_tilt=vel_tilt)

    def crescendo(
        self,
        start_scale: float,
        end_scale: float,
        start_beat: float | None = None,
        end_beat: float | None = None,
    ) -> Part:
        return crescendo(self, start_scale, end_scale, start_beat=start_beat, end_beat=end_beat)

    def clamp_range(self, low: PitchLike, high: PitchLike) -> Part:
        return clamp_range(self, low=low, high=high)

    def filter(self, pred: Callable[[Note], bool]) -> Part:
        return Part(n.copy() for n in self if pred(n))

    def map(self, fn: Callable[[Note], Note]) -> Part:
        return Part(fn(n.copy()) for n in self)

    def span(self) -> float:
        """End beat of the latest note release (0.0 if empty)."""
        return max((n["start_time"] + n["duration"] for n in self), default=0.0)


# ============================================================================
# GENERATORS
# ============================================================================

def N(pitch: PitchLike, start: float, dur: float, vel: int = 80) -> Note:
    """Create one note dict: pitch (MIDI int or 'D4'), start (beats), dur (beats), vel (1..127)."""
    return {
        "pitch": P(pitch),
        "start_time": round(float(start), 5),
        "duration": max(0.02, round(float(dur), 5)),
        "velocity": max(1, min(127, int(round(vel)))),
    }


def seq(
    items: Sequence[tuple[Any, ...]],
    offset: float = 0.0,
    vel: int = 90,
    gap: float = 0.04,
) -> Part:
    """Build notes from `[(pitch_or_chord, start, dur[, vel]), ...]`.

    Compatible with `abl.seq`: shortens each note by `gap` so repeated notes retrigger cleanly.
    """
    out = Part()
    for item in items:
        p_spec, st, dur = item[0], float(item[1]), float(item[2])
        v = int(item[3]) if len(item) > 3 else vel
        if p_spec is None:
            continue
        d = max(0.02, dur - gap)
        if isinstance(p_spec, (list, tuple)):
            for p in p_spec:
                out.append(N(p, st + offset, d, v))
        else:
            out.append(N(p_spec, st + offset, d, v))
    return out


def melody(
    tokens: Sequence[Any],
    step: float = 0.5,
    start: float = 0.0,
    vel: int = 88,
    leg: float = 0.92,
) -> Part:
    """Horizontal sequential melody builder (auto-advances beat cursor).

    Each token in `tokens` may be:
      - `None` or `'.'` / `'-'` : rest for `step` beats
      - `'D4'` or `62`          : note for `step` beats
      - `('A4', 1.5)`           : note for 1.5 beats
      - `('A4', 1.5, 96)`       : note for 1.5 beats at velocity 96
      - `(None, 1.0)`           : rest for 1.0 beat
      - `['D4', 'F4']`          : chord for `step` beats
    """
    out = Part()
    t = float(start)
    for tok in tokens:
        if tok is None or tok in (".", "-", "_"):
            t += step
            continue
        if isinstance(tok, tuple):
            p_spec = tok[0]
            dur = float(tok[1]) if len(tok) > 1 else step
            v = int(tok[2]) if len(tok) > 2 else vel
            if p_spec is not None and p_spec not in (".", "-", "_"):
                pitches = p_spec if isinstance(p_spec, (list, tuple)) else [p_spec]
                for p in pitches:
                    out.append(N(p, t, max(0.02, dur * leg), v))
            t += dur
        elif isinstance(tok, list):
            for p in tok:
                out.append(N(p, t, max(0.02, step * leg), vel))
            t += step
        else:
            out.append(N(tok, t, max(0.02, step * leg), vel))
            t += step
    return out


def hold(
    chords: Sequence[str | Sequence[PitchLike]],
    beats_each: float = 4.0,
    total: float | None = None,
    vel: int = 80,
    start: float = 0.0,
    gap: float = 0.05,
    octave: int = 4,
    drop2: bool = False,
) -> Part:
    """Sustained block chords cycling through `chords` (symbols like 'Dm9' or pitch lists)."""
    if not chords:
        return Part()
    resolved = [chord(c, octave=octave, drop2=drop2) if isinstance(c, str) else [P(x) for x in c] for c in chords]
    total_beats = float(total) if total is not None else beats_each * len(resolved)
    out = Part()
    t = float(start)
    i = 0
    while t < start + total_beats - 1e-9:
        dur = min(beats_each, start + total_beats - t)
        for p in resolved[i % len(resolved)]:
            out.append(N(p, t, max(0.02, dur - gap), vel))
        t += beats_each
        i += 1
    return out


def arp(
    tones: str | Sequence[PitchLike],
    start: float = 0.0,
    beats: float = 4.0,
    step: float = 0.5,
    pattern: Sequence[int] | None = None,
    vel: int = 76,
    accent: int = 10,
    leg: float = 0.88,
    ramp_to: int | None = None,
    octave: int = 4,
) -> Part:
    """Arpeggiate `tones` (chord symbol or pitch list) on a `step`-beat grid."""
    pool = chord(tones, octave=octave) if isinstance(tones, str) else [P(x) for x in tones]
    if not pool:
        return Part()
    pat = list(pattern) if pattern is not None else list(range(len(pool)))
    n = max(1, int(round(beats / step)))
    out = Part()
    for i in range(n):
        v = float(vel) if ramp_to is None else vel + (ramp_to - vel) * (i / max(1, n - 1))
        if i % len(pat) == 0:
            v += accent
        p = pool[pat[i % len(pat)] % len(pool)]
        out.append(N(p, start + i * step, max(0.02, step * leg), int(round(v))))
    return out


def grid(
    pitch: PitchLike,
    hits: Sequence[float] | str,
    bars: int = 1,
    vel: int = 95,
    dur: float = 0.25,
    start: float = 0.0,
    bar_len: float = 4.0,
    accent: int = 14,
    ghost_scale: float = 0.45,
) -> Part:
    """Drum / ostinato step pattern across `bars`.

    `hits` can be either:
      - Beat offsets within a bar: `[0, 1.5, 2.5]` (exact `abl.grid` syntax)
      - Step string divided evenly across `bar_len`: e.g. `"x.o.x.g."` where
        `x`/`X` = accented hit, `o`/`1` = normal hit, `g` = ghost hit, `.`/`-` = rest (spaces ignored).
    """
    p = P(pitch)
    out = Part()
    if isinstance(hits, str):
        cells = [c for c in hits if not c.isspace()]
        if not cells:
            return out
        step = bar_len / len(cells)
        for b in range(bars):
            for idx, ch in enumerate(cells):
                t = start + b * bar_len + idx * step
                if ch in ("x", "X"):
                    out.append(N(p, t, dur, vel + accent))
                elif ch in ("o", "O", "1"):
                    out.append(N(p, t, dur, vel))
                elif ch in ("g", "G"):
                    out.append(N(p, t, dur, int(round(vel * ghost_scale))))
    else:
        for b in range(bars):
            for h in hits:
                out.append(N(p, start + b * bar_len + float(h), dur, vel))
    return out


def bassline(
    chords: Sequence[str | Sequence[PitchLike]],
    beats_each: float = 4.0,
    pattern: str = "root_fifth",
    start: float = 0.0,
    vel: int = 84,
    octave: int = 2,
) -> Part:
    """Generate a bassline from chord symbols or pitch lists.

    Patterns: `'root'`, `'root_fifth'`, `'pulse'`, `'walking'`.
    """
    parsed = [chord(c, octave=octave) if isinstance(c, str) else [P(x) for x in c] for c in chords]
    out = Part()
    for i, tones in enumerate(parsed):
        r = tones[0]
        third = tones[1] if len(tones) > 1 else r + 3
        fifth = tones[2] if len(tones) > 2 else r + 7
        off = start + i * beats_each
        nxt = parsed[(i + 1) % len(parsed)][0]
        if pattern == "root":
            out.append(N(r, off, beats_each - 0.1, vel))
        elif pattern == "root_fifth":
            half = beats_each / 2.0
            out.append(N(r, off, half - 0.08, vel))
            out.append(N(fifth, off + half, half - 0.08, vel - 8))
        elif pattern == "pulse":
            n_q = max(1, int(round(beats_each)))
            for q in range(n_q):
                out.append(N(r, off + q, 0.72, vel + (4 if q == 0 else -8)))
        elif pattern == "walking":
            n_q = max(1, int(round(beats_each)))
            approach = nxt - 1 if nxt > r else nxt + 1
            walk = [r, third, fifth, approach]
            for q in range(n_q):
                p = walk[q] if q < len(walk) else approach
                out.append(N(p, off + q, 0.88, vel + (5 if q == 0 else -4)))
        else:
            raise ValueError(f"Unknown bassline pattern: {pattern!r}")
    return out


# ============================================================================
# PURE COMBINATORS (TRANSFORM & COMPOSE PARTS)
# ============================================================================

def shift(
    notes: Iterable[Note],
    beats: float = 0.0,
    semis: int = 0,
    vel_scale: float = 1.0,
    vel_add: int = 0,
) -> Part:
    """Time-shift, transpose, and/or scale velocity without mutating inputs."""
    return Part(
        {
            **n,
            "start_time": round(float(n["start_time"]) + beats, 5),
            "pitch": max(0, min(127, int(n["pitch"]) + semis)),
            "velocity": max(1, min(127, int(round(n["velocity"] * vel_scale + vel_add)))),
        }
        for n in notes
    )


def repeat(notes: Iterable[Note], times: int, span: float | None = None) -> Part:
    """Repeat a phrase `times` times, advancing by `span` beats each cycle."""
    src = list(notes)
    if not src or times <= 0:
        return Part()
    step = float(span) if span is not None else max(n["start_time"] + n["duration"] for n in src)
    out = Part()
    for k in range(times):
        out.extend(shift(src, beats=k * step))
    return out


def layer(*parts: Iterable[Note]) -> Part:
    """Merge multiple note lists in parallel, sorted by (start_time, pitch)."""
    merged = [n.copy() for part in parts for n in part]
    merged.sort(key=lambda n: (n["start_time"], n["pitch"]))
    return Part(merged)


def cat(*clips: tuple[Iterable[Note], float]) -> Part:
    """Concatenate `(notes, span_beats)` sections sequentially along the timeline."""
    out = Part()
    cursor = 0.0
    for notes, span in clips:
        out.extend(shift(notes, beats=cursor))
        cursor += float(span)
    return out


def slice_beats(notes: Iterable[Note], start: float, end: float, rebase: bool = False) -> Part:
    """Keep notes whose start_time falls in `[start, end)`; optionally shift `start` -> 0."""
    out = Part()
    for n in notes:
        st = float(n["start_time"])
        if start - 1e-9 <= st < end - 1e-9:
            dur = min(float(n["duration"]), end - st)
            out.append({
                **n,
                "start_time": round(st - start if rebase else st, 5),
                "duration": max(0.02, round(dur, 5)),
            })
    return out


def swing(notes: Iterable[Note], amount: float = 0.58, grid_step: float = 0.5) -> Part:
    """Apply swing feel by delaying off-beat subdivisions (`amount=0.5` straight, `0.62` jazz)."""
    pair = grid_step * 2.0
    delta = (amount - 0.5) * pair
    out = Part()
    for n in notes:
        st = float(n["start_time"])
        pos = st % pair
        if abs(pos - grid_step) < grid_step * 0.25:
            st += delta
        out.append({**n, "start_time": round(max(0.0, st), 5)})
    return out


def humanize(
    notes: Iterable[Note],
    timing: float = 0.014,
    vel: int = 4,
    dur: float = 0.0,
    seed: int = 0,
) -> Part:
    """Deterministic micro-timing, velocity, and duration humanization."""
    rng = random.Random(seed)
    out = Part()
    for n in notes:
        st = max(0.0, float(n["start_time"]) + rng.uniform(-timing * 0.5, timing))
        v = max(1, min(127, int(n["velocity"]) + rng.randint(-vel, vel)))
        d = max(0.02, float(n["duration"]) + (rng.uniform(-dur, dur) if dur > 0 else 0.0))
        out.append({**n, "start_time": round(st, 5), "duration": round(d, 5), "velocity": v})
    return out


def strum(
    notes: Iterable[Note],
    spread: float = 0.025,
    direction: str = "up",
    vel_tilt: int = 0,
    chord_tol: float = 0.005,
) -> Part:
    """Roll simultaneous chord tones by `spread` beats per voice (`direction`: 'up'|'down'|'alt').

    `vel_tilt > 0` gently emphasizes the top (soprano) voice of each chord.
    """
    src = sorted((n.copy() for n in notes), key=lambda x: (x["start_time"], x["pitch"]))
    groups: list[list[Note]] = []
    for n in src:
        if groups and abs(n["start_time"] - groups[-1][0]["start_time"]) <= chord_tol:
            groups[-1].append(n)
        else:
            groups.append([n])

    out = Part()
    for gi, grp in enumerate(groups):
        if len(grp) == 1:
            out.append(grp[0])
            continue
        ordered = list(grp)
        if direction == "down" or (direction == "alt" and gi % 2 == 1):
            ordered.reverse()
        k_max = max(1, len(ordered) - 1)
        for i, n in enumerate(ordered):
            # Velocity tilt always indexed low->high pitch
            pitch_rank = grp.index(n) / k_max - 0.5
            v = max(1, min(127, int(round(n["velocity"] + vel_tilt * pitch_rank * 2.0))))
            out.append({
                **n,
                "start_time": round(n["start_time"] + i * spread, 5),
                "velocity": v,
            })
    return out


def crescendo(
    notes: Iterable[Note],
    start_scale: float,
    end_scale: float,
    start_beat: float | None = None,
    end_beat: float | None = None,
) -> Part:
    """Linearly scale note velocities from `start_scale` to `end_scale` across a beat range."""
    src = list(notes)
    if not src:
        return Part()
    b0 = float(start_beat) if start_beat is not None else min(n["start_time"] for n in src)
    b1 = float(end_beat) if end_beat is not None else max(n["start_time"] for n in src)
    span = max(1e-6, b1 - b0)
    out = Part()
    for n in src:
        frac = max(0.0, min(1.0, (n["start_time"] - b0) / span))
        sc = start_scale + (end_scale - start_scale) * frac
        out.append({**n, "velocity": max(1, min(127, int(round(n["velocity"] * sc))))})
    return out


def clamp_range(notes: Iterable[Note], low: PitchLike, high: PitchLike) -> Part:
    """Octave-fold pitches into `[low, high]` (e.g. clamp_range(marimba, 'C1', 'C5'))."""
    lo, hi = P(low), P(high)
    out = Part()
    for n in notes:
        p = int(n["pitch"])
        while p < lo and p + 12 <= hi:
            p += 12
        while p > hi and p - 12 >= lo:
            p -= 12
        out.append({**n, "pitch": max(lo, min(hi, p))})
    return out


def pipe(notes: Iterable[Note], *fns: Callable[[Part], Part]) -> Part:
    """Thread `notes` left-to-right through unary combinators."""
    cur = Part(notes)
    for fn in fns:
        cur = Part(fn(cur))
    return cur


# ============================================================================
# CC AUTOMATION COMBINATORS
# ============================================================================

def cc_set(beat: float, cc: int, val: int) -> list[CCEvent]:
    """Single MIDI CC event tuple list."""
    return [(round(float(beat), 5), int(cc), max(0, min(127, int(val))))]


def cc_ramp(
    start_beat: float,
    end_beat: float,
    cc: int,
    v0: int,
    v1: int,
    steps: int = 16,
) -> list[CCEvent]:
    """Smooth linear MIDI CC ramp (expression CC11, vibrato CC1, filter CC74, etc.)."""
    n = max(2, int(steps))
    out: list[CCEvent] = []
    for i in range(n):
        f = i / (n - 1)
        b = start_beat + (end_beat - start_beat) * f
        v = int(round(v0 + (v1 - v0) * f))
        out.append((round(b, 5), int(cc), max(0, min(127, v))))
    return out


def cc_lfo(
    start_beat: float,
    end_beat: float,
    cc: int,
    center: int = 64,
    depth: int = 20,
    period_beats: float = 2.0,
    steps_per_beat: int = 8,
) -> list[CCEvent]:
    """Sine-wave MIDI CC modulation (organic breath/vibrato/pad filter sweep)."""
    n = max(2, int(round((end_beat - start_beat) * steps_per_beat)))
    out: list[CCEvent] = []
    for i in range(n + 1):
        b = start_beat + (end_beat - start_beat) * (i / n)
        v = center + depth * math.sin(2.0 * math.pi * (b - start_beat) / max(1e-6, period_beats))
        out.append((round(b, 5), int(cc), max(0, min(127, int(round(v))))))
    return out


def sustain_pedal(
    change_beats: Sequence[float],
    down_val: int = 100,
    lift_gap: float = 0.08,
    cc: int = 64,
) -> list[CCEvent]:
    """Automatic pianist sustain pedal: lifts `lift_gap` before each chord change and depresses cleanly."""
    events: list[CCEvent] = []
    for i, b in enumerate(change_beats):
        if i > 0:
            events.append((round(max(0.0, b - lift_gap), 5), cc, 0))
        events.append((round(float(b) + 0.01, 5), cc, max(0, min(127, int(down_val)))))
    return events


# ============================================================================
# SELF-TEST
# ============================================================================

if __name__ == "__main__":
    assert P("C4") == 60 and P("A4") == 69 and P("Bb3") == 58 and P("F#5") == 78 and P(60) == 60
    assert scale("D4", "dorian") == [62, 64, 65, 67, 69, 71, 72]
    assert chord("Dm9", octave=3) == [50, 53, 57, 60, 64]
    assert chord("C/E", octave=4)[0] == 52  # E3 in bass

    prog = voice_lead(["Dm9", "Bbmaj7", "Gm9", "A7sus4"], center="C4")
    assert len(prog) == 4 and all(len(c) >= 4 for c in prog)

    # Pure functional & fluent chaining produce identical list[dict] compatible with studio.py
    p1 = (
        hold(["Dm9", "A7sus4"], beats_each=4, vel=72)
        .strum(0.025, vel_tilt=6)
        .repeat(2, span=8)
        .crescendo(0.8, 1.1)
        .humanize(timing=0.01, vel=3, seed=42)
    )
    assert isinstance(p1, list) and len(p1) == 18
    assert p1[0]["start_time"] >= 0.0

    # Grid supports both beat list and string pattern, plus parallel `|` layering & swing
    g1 = grid("C2", [0, 2], bars=2, bar_len=4)
    g2 = grid("F#2", "x.o.x.g.", bars=2, bar_len=4)
    drums = (g1 | g2).swing(0.62)
    assert len(drums) == 4 + 8

    # Melody horizontal builder
    mel = melody(["D4", ("F4", 1.0), ".", ("A4", 1.5, 96)], step=0.5)
    assert [n["pitch"] for n in mel] == [62, 65, 69]
    assert [n["start_time"] for n in mel] == [0.0, 0.5, 2.0]

    # Sequential cat & range clamping (e.g. Terkelsen Marimba <= C5=72)
    song = cat((mel, 4.0), (mel.transpose(12), 4.0)).clamp_range("C1", "C5")
    assert max(n["pitch"] for n in song) <= 72 and max(n["start_time"] for n in song) == 6.0

    # CC helpers
    ped = sustain_pedal([0, 4, 8])
    assert len(ped) == 5 and ped[1][2] == 0 and ped[2][2] == 100
    assert len(cc_ramp(0, 4, 11, 50, 110, steps=8)) == 8
    print("compose.py self-test OK!")
