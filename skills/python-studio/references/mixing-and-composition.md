# Composition, Humanization & Mixing Recipes

## 1. Making MIDI Sound Like Real Musicians (Not Programmed Sequencers)

1. **Swing & Micro-Timing**
   - Jazz swing: place offbeat 8th notes around `+0.64` to `+0.67` of a beat (not straight `0.50`).
   - Neo-soul / broken-beat / Dilla drag: nudge main backbeat snares `+15–35 ms` late (`+0.03–0.07` beats depending on BPM) while keeping kick and bass locked.
   - Add subtle deterministic random jitter (`random.Random(seed)`): `±6–12 ms` on rhythm instruments, `+10–24 ms` laid-back rubato on solo horns/vocals.
2. **Chord Voicing Touch (Piano / Keys)**
   - Never give every note of a chord identical velocity and timestamp.
   - Voice the **top melody/guide-tone note `+5 to +8` louder** than inner harmony notes, keep inner voices `-4 to -6` softer, and spread chord attacks across `10–25 ms` (gentle upward hand roll).
3. **Solo Winds / Brass / Strings Expression**
   - Keep horn/wind lines **strictly monophonic** (trim previous note duration `20–30 ms` before the next attack so sampler voices don't overlap awkwardly).
   - Leave **real breath rests** between phrases!
   - Add subtle **grace-note scoops** (`0.08–0.11` beats before select sustained notes, velocity `-20 to -25` softer, half-step or whole-step below target pitch).
   - Automate **MIDI CC expression** when supported by the `.sfz` (e.g., `MTG Alto Sax`: start sustained notes straight-tone `CC 1 = 8`, bloom jazz vibrato to `CC 1 = 32–38` halfway through notes `>= 1.25` beats!).
4. **Bass & Drum Realism**
   - Acoustic upright bass: add quiet short muted finger ghost thumps (`dur = 0.15` beats, `vel = 30–42`) on swung offbeats leading into downbeats.
   - Jazz drums: keep feathered kick gentle (`vel 45–75`), ghost snares soft (`vel 22–40`), and vary ride cymbal velocity organically across the swing pattern.
5. **Clean Ending Tail**
   - Stop all notes at least `2.5–4.0` seconds before `duration_sec` so reverb and cymbal/piano decays reach natural stillness before the file edge.

---

## 2. Raw Stem Gain Calibration (Critical!)

Open-source `.sfz` libraries are recorded at wildly different RMS levels (e.g., a close-miked piano or EZdrummer often peaks around `0.40–0.60`, while a solo sax or acoustic double bass `.sfz` may peak at `0.04–0.15`—12 to 20 dB quieter!).

- Always print per-stem raw peaks (`float(np.max(np.abs(audio)))`) during render so you spot level mismatches immediately.
- Use `gain_db` in `mix_and_master()` to bring quieter stems into the pocket before final listening.

---

## 3. Pedalboard Mixing Recipes by Genre

### Acoustic Jazz Quartet (1959 Studio Room)
- **Drums (`EZdrummer`)**: Pan `+0.14`, `room_send: 0.05` (EZdrummer already has studio overheads!), `HighpassFilter(42)`, gentle `-1.2 dB` dip at `4.5 kHz`, `+1.2 dB` air shelf at `8.5 kHz`, `Compressor(-16, 2.0, attack=14ms)`.
- **Upright Bass**: Pan `-0.02`, `room_send: 0.06`, `HighpassFilter(36)`, `+2.5 dB @ 120 Hz` wood body, `+2.2 dB @ 720 Hz` finger pluck, `-2.5 dB` high shelf `@ 3.8 kHz`, subtle `Distortion(1.8 dB)`, `Compressor(-20, 2.2)`.
- **Grand Piano**: Pan `-0.22`, `room_send: 0.18`, `HighpassFilter(75)`, `+1.5 dB @ 300 Hz`, ribbon-mic roll-off `HighShelfFilter(5200, -2.5)`, `Distortion(1.2 dB)`, `Compressor(-18, 1.8)`.
- **Lead Sax / Horn**: Pan `+0.08`, `room_send: 0.24`, `HighpassFilter(170)`, `+1.8 dB @ 520 Hz` chest warmth, `-2.2 dB @ 2.8 kHz` honk guard, `HighShelfFilter(7200, -1.8)`, `Distortion(1.8 dB)`, tiny `Chorus(rate_hz=0.45, depth=0.10, mix=0.05)`, `Compressor(-24, 2.2)`.
- **Shared Studio Room**: `Reverb(room_size=0.42, damping=0.68, wet_level=1.0, dry_level=0.0, width=0.88)`.

### Chamber / Orchestral
- Use a larger, darker shared hall (`Reverb(room_size=0.72, damping=0.55, wet_level=1.0, dry_level=0.0, width=0.95)`), wider traditional stage panning (harp/violins left, celli right, piano/soloists near center), gentler master compression (`ratio=1.3`, `threshold=-10 dB`) to preserve wide dynamic range (`LRA >= 8–12 LU`), and target `-18 to -16 LUFS`.

### Electronic / Nu-Jazz / Groove
- High-pass non-bass tracks at `100–160 Hz` so sub-bass and kick lock cleanly; keep bass dead center (`pan=0.0`, `room_send=0.0`); tighter drum room (`room_size=0.28`, `damping=0.75`); target `-14 to -12 LUFS` with `Limiter(threshold_db=-1.0)`.

---

## 4. Mandatory Listen-Back & Audit Loop

Never ship Pass 1 unheard:
1. Render `renders/<track>_pass1.mp3`.
2. **Listen directly** to the full `.mp3` via `read_file`.
3. Audit honestly across every section:
   - Is every featured instrument clearly audible without masking?
   - Any harsh/shrill upper frequencies, boxy low-mids, or robotic transitions?
   - Are dynamics contrasting cleanly across sections, and does the outro decay smoothly to silence?
   - Check `ebur128` stats: **True Peak strictly `<= -1.0 dBFS`** (zero clipping!), appropriate integrated LUFS for the genre.
4. Apply targeted fixes, render Pass 2 (`renders/<track>_final.mp3`), and listen again to verify every fix landed.
