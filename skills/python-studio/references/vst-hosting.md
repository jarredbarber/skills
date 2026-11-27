# Headless VST / AU Plugin Hosting Notes

## 1. Choosing the Right Engine (`studio.py`)

| Use Case | Function | Underlying Engine | Why |
|---|---|---|---|
| `.sfz` sample libraries | `render_sfz()` | `sfizz_render` | Zero GUI, deterministic, reads CCs & round-robins natively, 20–40× real-time |
| Multi-out VST2/VST3 samplers (EZdrummer, Kontakt, drum ROMplers) | `render_vst()` | `dawdreamer` | Handles 16–32 output buses safely, provides real DAW transport/BPM playhead, supports `load_state()` |
| Stereo single-bus VST3 / macOS AU synths (Vital, Surge XT, Dexed, Pianoteq) | `render_pedalboard_instrument()` | Spotify `pedalboard` | Clean Pythonic parameter access (`inst.cutoff = 0.5`), native macOS AU (`.component`) support |
| Mixing & Mastering FX | `mix_and_master()` | Spotify `pedalboard` | Built-in EQ/Comp/Reverb/Limiter + can mix third-party VST3/AU FX plugins inline (`load_plugin(...)`) |

## 2. Critical macOS Gotcha: Async Sample Preloading (`CFRunLoopRunInMode`)

Many commercial macOS sampler plugins (notably **Toontrack EZdrummer / Superior Drummer**) stream sample kits asynchronously on the macOS Cocoa main run loop (`NSRunLoop`).

- **Symptom**: Plugin loads cleanly with zero errors, `render()` finishes in `0.1s`, and the output buffer is silence (`peak ~ 1e-10`). Calling `time.sleep(4)` does **not** help because `time.sleep` blocks the main thread without dispatching Cocoa events.
- **Solution (already built into `studio.render_vst`)**: After `engine.load_graph([(proc, [])])`, pump CoreFoundation's run loop via `ctypes`:
  ```python
  _pump_macos_runloop(4.0)  # pumps CFRunLoopRunInMode(kCFRunLoopDefaultMode, 0.05, False)
  ```
- If a huge multi-GB library still renders silent on first try, increase `preload_sec=8.0`.

## 3. Multi-Bus Audio Units & `SIGBUS` / `SIGSEGV` in Pedalboard

Some 16–32 channel multi-out Audio Units (e.g. `EZdrummer.component`) crash with `SIGBUS`/`SIGSEGV` when invoked as an instrument in `pedalboard` because `pedalboard` allocates a stereo buffer. Always route multi-out samplers through `render_vst()` (`dawdreamer`), which allocates all 32 bus channels and extracts channels `[0, 1]` (main stereo mix) cleanly.

## 4. Selecting Kits / Patches Headlessly via Binary State Blobs

Complex samplers don't expose "load Jazz EZX" or "load Felt Piano preset" as a numeric parameter. Capture the exact plugin state **once** in a short interactive helper, then reuse it headlessly forever:

### With DawDreamer (`.state` file)
```python
import dawdreamer as daw
engine = daw.RenderEngine(44100, 512)
proc = engine.make_plugin_processor("inst", "/Library/Audio/Plug-Ins/VST/EZdrummer.vst")
proc.open_editor()  # Pick your kit/mixer settings in the GUI, then close the window
proc.save_state("presets/ezdrummer_jazz.state")
```
Then in any headless render:
```python
audio = render_vst("ezdrummer", notes, bpm=168.0, duration_sec=150.0, state_path="presets/ezdrummer_jazz.state")
```

### With Spotify Pedalboard (`raw_state`)
```python
from pathlib import Path
from pedalboard import load_plugin
inst = load_plugin("/Library/Audio/Plug-Ins/VST3/Vital.vst3")
inst.show_editor()  # Pick your patch, then close the window
Path("presets/vital_pad.state").write_bytes(inst.raw_state)
```
Then pass `state_path="presets/vital_pad.state"` to `render_pedalboard_instrument()`.

## 5. CPU Architecture Caveat (Apple Silicon `arm64` vs `x86_64`)

- Python in `~/.venvs/python-studio` runs natively as `arm64` on Apple Silicon Macs.
- Every `.vst`, `.vst3`, or `.component` loaded into Python (`dawdreamer` or `pedalboard`) **must contain an `arm64` slice** (check with `file /path/to/Plugin.vst3/Contents/MacOS/*`).
- Intel-only (`x86_64`) plugins will fail to load in an `arm64` Python process. (By contrast, `sfizz_render` runs as a separate subprocess, so macOS Rosetta 2 executes an `x86_64` `sfizz_render` binary transparently.)
