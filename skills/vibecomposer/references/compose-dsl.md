# Compositional Combinator DSL (`compose.py`)

`compose.py` is a zero-dependency pure functional combinator library layered cleanly on top of `studio.py`. Every generator and transform returns a `Part` — an immutable-by-convention subclass of `list[dict]` containing standard `N(pitch, start, dur, vel)` dicts, so it passes directly into `render_sfz`, `render_vst`, `write_midi`, `Session.render_*_track`, or `ableton/abl.py` with zero conversion.

```python
from compose import (
    P, scale, chord, voice_lead,
    N, seq, melody, hold, arp, grid, bassline,
    shift, repeat, layer, cat, slice_beats, swing, humanize, strum, crescendo, clamp_range, pipe,
    cc_set, cc_ramp, cc_lfo, sustain_pedal,
)
```

## 1. Pitches, Scales & Harmony
All functions accept either MIDI ints (`60`) or note names (`"C4"`, `"Bb3"`, `"F#5"`).

- `P("Bb3")` → `58`
- `scale("D4", "dorian", octaves=2)` → sorted MIDI pitch list (`major`, `minor`, `dorian`, `phrygian`, `lydian`, `mixolydian`, `harmonic_minor`, `melodic_minor`, `pentatonic`, `minor_pentatonic`, `blues`, `ethio_tizita`, `ethio_bati`, `ethio_ambassel`, `whole_tone`, `diminished`)
- `chord("Dm9", octave=3, inversion=0, drop2=False)` → `[50, 53, 57, 60, 64]` (supports slash chords like `"C/E"`, extensions `maj7#11`, `7alt`, `m7b5`, `6/9`, `add9`, `7sus4`, `m11`, `13`)
- `voice_lead(["Dm9", "Bbmaj7", "Gm9", "A7sus4"], center="C4")` → smoothly voice-led chord voicings minimizing voice movement

## 2. Generators (All Return `Part`)
- **`N(pitch, start, dur, vel=80)`** — single note dict
- **`seq(items, offset=0, vel=90, gap=0.04)`** — `[(pitch_or_chord, start, dur[, vel]), ...]` with automatic retrigger gap
- **`melody(tokens, step=0.5, start=0.0, vel=88, leg=0.92)`** — horizontal cursor-advancing melody:
  ```python
  lead = melody(["D4", ("F4", 1.0), ".", ("A4", 1.5, 96), ["D5", "F5"]], step=0.5)
  ```
- **`hold(chords, beats_each=4.0, total=None, vel=80, start=0.0, drop2=False)`** — sustained chord progression (chord symbols or pitch lists)
- **`arp(tones, start=0.0, beats=4.0, step=0.5, pattern=None, vel=76, accent=10, ramp_to=None)`** — arpeggiator with optional index `pattern=[0,2,3,4,5,4,3,2]` and linear velocity ramp
- **`grid(pitch, hits, bars=1, vel=95, dur=0.25, start=0.0, bar_len=4.0)`** — accepts beat lists `[0, 1.5, 2.5]` OR step strings `"x.o.x.g."` (`x` accent, `o` normal, `g` ghost, `.` rest)
- **`bassline(chords, beats_each=4.0, pattern="root_fifth", octave=2)`** — chord-aware `"root"`, `"root_fifth"`, `"pulse"`, or `"walking"` basslines

## 3. Pure Combinators & Fluent Chaining
Use either standalone functions (`humanize(swing(part, 0.60))`) or fluent method chaining on `Part`:

```python
prog = voice_lead(["Dm9", "Bbmaj7", "Gm9", "A7sus4"], center="C4")

piano = (
    hold(prog, beats_each=4, vel=68)
    .strum(0.025, vel_tilt=6)         # roll upward & bring out top voice
    .repeat(4, span=16)               # tile 4× across 64 beats
    .crescendo(0.85, 1.15)            # smooth dynamic swell
    .humanize(timing=0.014, vel=3, seed=1)
)

drums = (
    grid("F#2", "x.ox.ox.", bars=4, vel=80)
    | grid("C2",  "x...o...", bars=4, vel=94)   # `|` layers parts in parallel
    | grid("D2",  "..x...x.", bars=4, vel=88)
).swing(0.60).humanize(timing=0.010, vel=5, seed=2)

# Assemble song form sequentially from (part, span_beats) sections
full_bass = cat((intro_bass, 16), (verse_bass, 32), (chorus_bass, 32))
```

Available transforms:
- `shift(beats, semis, vel_scale, vel_add)` / `.at(beats)` / `.transpose(semis)` / `.gain(scale)`
- `repeat(times, span)` · `layer(*parts)` (`a | b`) · `cat((p1, len1), (p2, len2), ...)` · `slice_beats(start, end, rebase)`
- `swing(amount=0.58, grid_step=0.5)` · `humanize(timing=0.014, vel=4, dur=0.0, seed=0)`
- `strum(spread=0.025, direction="up"|"down"|"alt", vel_tilt=0)` · `crescendo(start_scale, end_scale)`
- `clamp_range(low, high)` (octave-folds pitches into an instrument's SFZ key range, e.g. `.clamp_range("C1", "C5")`)
- `.filter(pred)` · `.map(fn)` · `pipe(notes, *fns)`

## 4. CC Automation Combinators
Return `list[(beat, cc_num, val)]` directly consumable by `render_sfz(..., cc_events=...)`:
- `sustain_pedal([0, 4, 8, 12], down_val=100, lift_gap=0.08)` — lifts pedal cleanly right before each chord change
- `cc_ramp(start_beat, end_beat, cc=11, v0=60, v1=115, steps=16)` — expression/filter swells
- `cc_lfo(start_beat, end_beat, cc=1, center=40, depth=25, period_beats=2.0)` — organic vibrato/breath
- `cc_set(beat, cc, val)` — single CC point
