# Instruments, SFZ Libraries & VST/AU Guide

## 1. Open-Source `.sfz` Sample Libraries (Zero DRM, Zero GUI)

Clone any repository into `~/.local/share/python-studio/sfz/` (`git clone --depth 1 <url>`). `studio.discover_sfz()` and `studio.resolve_sfz()` pick them up automatically.

All repositories below live under the open-source [`sfzinstruments`](https://github.com/sfzinstruments) catalog (browse full list at `https://sfzinstruments.github.io/`):

### Acoustic Pianos & Keys
| Library | Repo (`github.com/sfzinstruments/...`) | Size | Notes & Key CCs |
|---|---|---:|---|
| **Splendid Grand Piano** | `SplendidGrandPiano` | ~73 MB | Warm Akai Steinway grand; `CC 64` half-pedal, `CC 70` string resonance, `CC 72` release |
| **Salamander Grand Piano** | `SalamanderGrandPiano` | ~730 MB | Deeply sampled 16-velocity Yamaha C5 concert grand |
| **Maestro Concert Grand** | `MatsHelgesson.MaestroConcertGrandPiano` | ~255 MB | Crisp classical/cinematic concert grand |
| **Headroom Piano** | `BengtNilsson.HeadroomPiano` | ~137 MB | Warm intimate upright/studio character |
| **jRhodes3c / 3d** | `jlearman.jRhodes3c` (18 MB) / `jlearman.jRhodes3d` (163 MB) | 18–163 MB | Vintage Fender Rhodes Mk I electric piano |
| **GregSullivan E-Pianos** | `GregSullivan.E-Pianos` | ~19 MB | Classic Wurlitzer & Rhodes tones |

### Basses (Upright & Electric)
| Library | Repo (`github.com/sfzinstruments/...`) | Size | Notes |
|---|---|---:|---|
| **1958 Otto Rubner Double Bass** | `dsmolken.double-bass` | ~259 MB | Authentic pizzicato (`C1–A3`, standard pitch) + arco + woody body noises |
| **Karoryfer Ergo** | `karoryfer.ergo` | ~196 MB | Mahogany electric upright bass |
| **Karoryfer Big Little Bass** | `karoryfer.big-little-bass` | ~257 MB | Punchy acoustic upright bass |
| **Karoryfer Meatbass / Sneakybass** | `karoryfer.meatbass` / `karoryfer.sneakybass` | ~250–330 MB | Electric fingered & funk bass |

### Woodwinds, Saxophones & Orchestral
| Library | Repo (`github.com/sfzinstruments/...`) | Size | Notes & Key CCs |
|---|---|---:|---|
| **MTG Solo Saxophones** | `MTG.SoloSax` | ~102 MB | Recorded Alto, Tenor, Soprano & Baritone saxes; `CC 1` vibrato, `CC 3` vib rate, `CC 11` expr, `CC 71` attack, `CC 72` release, `CC 80` key/breath noise |
| **Karoryfer Bear Sax** | `karoryfer.bear-sax` | ~127 MB | Gritty jazz baritone sax |
| **Ixox Flute** | `Ixox.Flute` | ~9 MB | Light, breathy solo acoustic flute |
| **Karoryfer Bigcat Cello** | `karoryfer-bigcat.cello` | ~129 MB | Solo acoustic cello |
| **VCSL / Virtual Playing Orchestra** | Search `sfzinstruments.github.io` | varies | Full free orchestral strings, brass, harp, timpani, percussion |

### Drums (`.sfz`)
| Library | Repo (`github.com/sfzinstruments/...`) | Size | Notes |
|---|---|---:|---|
| **Karoryfer Swirly Drums** | `karoryfer.swirly-drums` | ~840 MB | Real jazz brush drum kit |
| **Karoryfer Unruly / Big Rusty Drums** | `karoryfer.unruly-drums` / `karoryfer.big-rusty-drums` | ~650 MB | Live room acoustic kits |

### Always Inspect `.sfz` Headers Before Writing MIDI!
Because `.sfz` files are plain text, run `head -n 50 path/to/instrument.sfz` before composing:
- Verify **exact MIDI note range** (`lokey` / `hikey` or comments like `C1..A3`)—don't guess octaves!
- Check **supported MIDI CCs** (`#define $VIBRATO 1`, `label_cc64=Sus.Pedal`, `label_cc80=Noises`) so you can automate expressive phrasing instead of static notes.
- Watch out for `(NL)` variants (e.g., `MTG Alto Sax (NL).sfz` = Non-Looped, which stops ringing after sample length; use the regular looped `.sfz` for held notes).

---

## 2. Free & Commercial VST3 / AU / VST2 Instruments

### Free Native Apple-Silicon Synths (Work Cleanly in `pedalboard` or `dawdreamer`)
- **Vital** (`vital.audio`) — Flagship wavetable synth (pads, leads, sub-bass, electronic/IDM).
- **Surge XT** (`surge-synthesizer.github.io`) — Massive hybrid open-source synth (3000+ presets).
- **Dexed** — Classic Yamaha DX7 FM synth (electric pianos, bells, marimbas, FM basses).
- **OB-Xd** — Lush Oberheim analog brass & pads.
- **Valhalla Supermassive** — Free lush algorithmic delay/reverb (loadable as an FX plugin in `pedalboard`!).

### High-Realism Sample Players (VST3/AU — Require 1-Time Preset `.state` Save)
- **Toontrack EZdrummer / Superior Drummer** (commercial; if already installed, drive via `render_vst("ezdrummer", ...)` with `dawdreamer`!).
- **Decent Sampler** (free VST3/AU + hundreds of free Pianobook felt pianos, upright basses, jazz kits, strings).
- **Orchestral Tools SINEplayer** (free player + free *SINEfactory* / *Rotary* big-band & jazz saxes/horns).
- **Spitfire Audio LABS** (free *Soft Piano*, *Strings*, *Choir*, *Autoharp*).
- **Native Instruments Kontakt Player** (free player + free *Strezov Creative Toolbox Piano*, *Sonixinema Contemporary Bass*).
- **Audio Modeling SWAM** (commercial physical-modeling saxophones, trumpets, strings—unmatched headless MIDI CC expressiveness).

---

## 3. Standard GM Drum MIDI Map (EZdrummer, SSD5, Most Acoustic Drum Kits)

| MIDI Note | Drum Hit | Notes |
|---:|---|---|
| `36` | Kick Drum | Jazz feathered kick: vel `45–75`; funk/rock: `95–118` |
| `37` | Snare Sidestick / Cross-stick | Essential for ballads, Bossa, quiet breakdowns |
| `38` | Snare Center | Low vel (`22–40`) triggers genuine soft ghost strokes in EZdrummer! |
| `40` | Snare Rimshot / Alt | Accent backbeats only (loud!) |
| `41` / `43` | Floor Tom (Low / High) | |
| `42` | Hi-Hat Closed | |
| `44` | Hi-Hat Pedal Chick | Crucial for jazz swing on beats 2 & 4 |
| `45` / `47` | Mid Tom (Low / High) | |
| `46` | Hi-Hat Open | Follow with `42` or `44` to choke cleanly |
| `48` / `50` | High Rack Tom | Note: in Ableton `Dry Session Kit` `48`=Crash and `50`=Ride, but in GM/EZdrummer `48/50` are Toms! |
| `49` / `57` | Crash Cymbal 1 / 2 | |
| `51` | **Ride Cymbal Bow** | Primary jazz swing voice (`ding, ding-a-ding`) |
| `53` | **Ride Cymbal Bell** | Phrase accents & climaxes |
