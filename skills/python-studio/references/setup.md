# Setup & Prerequisites

Everything runs in a single isolated Python virtual environment plus `sfizz_render` and `ffmpeg`.

## 1. Create the Python Virtual Environment

Using `uv` (recommended—fast and deterministic) with Python 3.12 (pre-built native wheels for both `pedalboard` and `dawdreamer` on macOS Apple Silicon and Linux):

```bash
uv venv ~/.venvs/python-studio --python 3.12
uv pip install --python ~/.venvs/python-studio/bin/python \
  pedalboard dawdreamer mido numpy scipy
```

Or with standard `python3 -m venv` + `pip`:

```bash
python3.12 -m venv ~/.venvs/python-studio
~/.venvs/python-studio/bin/pip install pedalboard dawdreamer mido numpy scipy
```

## 2. Install `ffmpeg` (for MP3 Encoding & EBU R128 Metering)

- **macOS**: `brew install ffmpeg`
- **Ubuntu/Debian**: `sudo apt install ffmpeg`

## 3. Install `sfizz_render` (for `.sfz` Sample Libraries)

### macOS (Prebuilt Release Binary — Fastest)
`sfizz` is not in Homebrew core, so fetch the official macOS release tarball into `~/.local/share/python-studio/sfizz`:

```bash
mkdir -p ~/.local/share/python-studio/sfizz
curl -sL https://github.com/sfztools/sfizz/releases/download/1.2.3/sfizz-1.2.3-macos.tar.gz \
  | tar -xz -C ~/.local/share/python-studio/sfizz --strip-components=1
```

Verify it runs (on Apple Silicon, Rosetta 2 executes the official `x86_64` binary transparently):

```bash
~/.local/share/python-studio/sfizz/usr/local/bin/sfizz_render --help
```

*(Optional native `arm64` build: `brew install cmake pkgconfig libsndfile`, clone `https://github.com/sfztools/sfizz`, and build with `-DSFIZZ_RENDER=ON`.)*

### Linux
- Ubuntu/Debian: `sudo apt install sfizz` (or grab the release tarball / AppImage from `https://github.com/sfztools/sfizz/releases`).

### Optional: FluidSynth (`.sf2` Fallback)
- **macOS**: `brew install fluid-synth`
- **Linux**: `sudo apt install fluidsynth`

## 4. Environment Variables (Optional Overrides)

`studio.py` auto-discovers everything from standard paths, or you can override:

| Variable | Default | Purpose |
|---|---|---|
| `PYTHON_STUDIO_HOME` | `~/.local/share/python-studio` | Base directory for `sfizz/` and `sfz/` |
| `PYTHON_STUDIO_SFZ_DIR` | `$PYTHON_STUDIO_HOME/sfz` | Root folder scanned by `discover_sfz()` |
| `PYTHON_STUDIO_SFIZZ` | auto-discovered | Explicit path to `sfizz_render` binary |

## 5. Quick Environment Self-Test

Run this check before starting a new project:

```bash
~/.venvs/python-studio/bin/python -c '
import sys; sys.path.insert(0, str(__import__("pathlib").Path("~/.claude/skills/python-studio").expanduser()))
import studio
print("sfizz:", studio.find_sfizz())
print("sfz count:", len(studio.discover_sfz()), list(studio.discover_sfz().keys())[:8])
print("plugins:", {k: len(v) for k, v in studio.discover_plugins().items()})
'
```
