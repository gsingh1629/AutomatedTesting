# AutomatedTesting — microphone listener

Small Python utility that opens the system default (or selected) microphone, reads audio in fixed-size blocks, and **logs when the signal RMS crosses a configurable threshold** (with debouncing so one sound does not spam the logs).

## Requirements

- Python 3.9 or newer
- macOS, Windows, or Linux with a working [PortAudio](http://www.portaudio.com/) stack (the `sounddevice` wheels often bundle binaries; if import fails, install PortAudio for your OS.)

## Setup

```bash
cd AutomatedTesting
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Usage

List input devices (indices for `--device`):

```bash
python listen_microphone.py --list-devices
```

Listen on the default microphone:

```bash
python listen_microphone.py
```

Common options:

| Option | Description |
|--------|-------------|
| `--threshold` | RMS at or above this value counts as sound (raise in a noisy room). |
| `--cooldown` | Minimum seconds between detection log lines. |
| `--device` | Input device index from `--list-devices`. |
| `--blocksize` | Frames per read (latency vs CPU). |
| `--samplerate` | Optional sample rate in Hz (default: device default). |
| `--log-level` | `DEBUG`, `INFO`, `WARNING`, or `ERROR` (default: `INFO`). |

Examples:

```bash
python listen_microphone.py --threshold 0.04 --log-level DEBUG
python listen_microphone.py --device 1 --cooldown 0.5
python listen_microphone.py --version
```

Stop the listener with **Ctrl+C**.

## macOS notes

1. **Microphone permission**: allow the terminal or IDE running Python under **System Settings → Privacy & Security → Microphone**.
2. If you see errors about PortAudio when installing or importing `sounddevice`, try:

   ```bash
   brew install portaudio
   pip install -r requirements.txt
   ```

## Pushing to GitHub

```bash
git remote add origin https://github.com/<your-user>/<your-repo>.git
git branch -M main
git push -u origin main
```

Create an empty repository on GitHub first, then use its URL in `git remote add`.

## License

No license file is included by default. Add a `LICENSE` file before publishing if you want to specify terms.
