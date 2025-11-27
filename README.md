# PyTorch TTS (Kokoro 82M)

This repository contains a PyTorch-based Text-to-Speech (TTS) application that leverages the `hexgrad/Kokoro-82M` model for speech synthesis. It can utilize NVIDIA GPUs for accelerated performance, achieving 36-96x faster than real-time on a tested NVIDIA RTX 3060. The application also supports running on a CPU, albeit at a much lower speed.

The application can be run as a simple command-line tool or as a persistent background daemon that listens for text from a named pipe, enabling system-wide TTS integration (e.g., via clipboard hotkeys).

## Features

- **Daemon Mode**: Operates as a persistent background service, listening for text written to a named pipe.
- **Streaming Playback**: Plays audio segments as they are generated, providing low-latency output.
- **System-wide Integration**: Includes helper scripts for integration with systems like Hyprland, allowing synthesis of clipboard content via hotkeys.

## System Requirements

- **OS**: Linux (tested on Arch Linux)
- **Hardware**:
  - An NVIDIA GPU with CUDA support is recommended for faster synthesis. The model typically uses approximately 500MB of VRAM. Performance can vary based on the specific GPU model.
  - The application will automatically use the CPU if a compatible GPU is not detected. This will result in **significantly** slower performance.
- **Python**: Python 3.11+
- **System Packages**:
  - `espeak-ng`: Required by the TTS model for phoneme generation.
  - `alsa-utils`: Provides `aplay` for audio playback.
  - `wl-paste`: (For Wayland users) to get clipboard content for the `tts-play-clipboard.sh` script.

## Setup Instructions

1.  **Clone the Repository**
    ```bash
    git clone <repository-url>
    cd pytorch_tts
    ```

2.  **Install System Dependencies (Arch Linux)**
    ```bash
    sudo pacman -S espeak-ng alsa-utils wl-roots
    ```
    *(Note: `wl-paste` is part of `wl-roots`)*

3.  **Create and Activate Virtual Environment**
    ```bash
    python -m venv venv
    source venv/bin/activate
    ```

4.  **Install Python Dependencies**
    Install PyTorch with CUDA support first, then the rest of the packages from `requirements.txt`.
    ```bash
    # Install PyTorch for CUDA 12.1 (compatible with recent drivers)
    pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu121

    # Install other dependencies
    pip install -r requirements.txt
    ```

5.  **Verify GPU Acceleration**
    Run the following command to ensure PyTorch can see your GPU:
    ```bash
    python -c "import torch; print(f'CUDA available: {torch.cuda.is_available()}\nDevice: {torch.cuda.get_device_name(0) if torch.cuda.is_available() else None}')"
    ```
    You should see `CUDA available: True` and your GPU's name.

## Usage

The main script is `synthesize.py`, which can be used in two primary modes: one-shot synthesis or as a background daemon.

### 1. One-Shot Synthesis

This mode is for synthesizing a single piece of text. The script reads from `stdin`.

**Examples:**

- **Pipe text directly:**
  ```bash
  echo "Hello, this is a test of the text-to-speech model." | python synthesize.py
  ```

- **Synthesize text from a file:**
  ```bash
  cat my_document.txt | python synthesize.py
  ```

- **Use a different voice and save the output:**
  ```bash
  echo "A different voice." | python synthesize.py --voice "en-us-amy-high" --save output/amy.wav
  ```

- **Run interactively:**
  ```bash
  python synthesize.py
  # The script will prompt you to enter text.
  ```

### 2. Daemon Mode

This mode runs the TTS service in the background, keeping the model loaded in memory for fast, repeated use. It listens for text on a named pipe at `/tmp/tts-pipe`.

Helper scripts are provided in the `scripts/` directory to manage the daemon.

- **Start the Daemon:**
  ```bash
  ./scripts/tts-daemon-start.sh
  ```
  This runs `synthesize.py --daemon` in the background.

- **Send Text to the Daemon:**
  You can send text to the daemon by writing to its named pipe.
  ```bash
  echo "This text will be spoken by the daemon." > /tmp/tts-pipe
  ```

- **Synthesize Clipboard Content:**
  The `tts-play-clipboard.sh` script is designed for this. It's especially useful when bound to a hotkey.
  ```bash
  # Ensure you have text in your clipboard
  ./scripts/tts-play-clipboard.sh
  ```

- **Stop the Daemon:**
  ```bash
  ./scripts/tts-daemon-stop.sh
  ```
  This gracefully stops the background process and cleans up the PID file.

### Clipboard Hotkey Integration (Hyprland Example)

You can bind the `tts-play-clipboard.sh` script to a hotkey in your window manager or desktop environment. Here is an example for `hyprland.conf`:

```conf
# Bind Super+Shift+S to speak clipboard content
bind = SUPER SHIFT, S, exec, /path/to/your/project/scripts/tts-play-clipboard.sh
```

## Command-Line Arguments

Usage for `synthesize.py`:

| Argument | Description | Default |
|---|---|---|
| `--daemon` | Run as a background daemon, reading from `/tmp/tts-pipe`. | `False` |
| `--voice TEXT` | The voice to use for synthesis. | `"af_heart"` |
| `--speed FLOAT` | Playback speed. | `1.0` |
| `--save FILE` | Path to save the output audio to a WAV file. | `None` |
| `--no-play` | Disable audio playback (useful with `--save`). | `False` |
| `--no-streaming` | Disable streaming playback and buffer all audio first. | `False` |
| `--device TEXT` | Device to use (`cuda` or `cpu`). | Auto-detect |
| `--list-voices`| List all available voices and exit. | `False` |

## Helper Scripts

The `scripts/` directory contains shell scripts for convenience:

- `tts-daemon-start.sh`: Starts the TTS daemon process.
- `tts-daemon-stop.sh`: Stops the TTS daemon process.
- `tts-play-clipboard.sh`: Sends the current clipboard content to the running daemon.
- `tts-stop.sh`: Force-stops any currently playing audio from this application.

## Performance

- **Real-time Factor**: **36-96x** (generates 1 minute of audio in ~1 second).
- **GPU Memory Usage**: ~500 MB VRAM.
- **Model Loading Time**: 2-5 seconds (occurs only once when the script or daemon starts).
- **Perceived Latency (Streaming)**: ~100-200 ms from text input to hearing the first sound.
