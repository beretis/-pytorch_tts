# Kokoro TTS (PyTorch) Implementation Plan for RTX 3060

This document outlines the step-by-step plan to implement and run the official PyTorch version of the Kokoro 82M text-to-speech model on an RTX 3060 GPU (12GB VRAM).

## System Overview

- **GPU**: NVIDIA RTX 3060 (12GB VRAM)
- **OS**: Arch Linux
- **Python**: 3.9+
- **Target Model**: Kokoro 82M (82M parameters, ~330MB fp32 / ~165MB fp16)
- **Expected Performance**: 36-96x real-time factor on GPU

## Prerequisites Checklist

Before starting implementation, verify:

- [ ] NVIDIA Driver installed with CUDA support
- [ ] `nvidia-smi` shows CUDA 12.4 (or compatible version)
- [ ] Python 3.9+ installed
- [ ] `espeak-ng` system package installed: `sudo pacman -S espeak-ng`

## Implementation Steps

### Step 1: Project Structure Setup

Create the project directory structure:

```bash
cd pytorch_tts/
mkdir -p venv
mkdir -p output
mkdir -p examples
```

**Purpose**: Organize code, virtual environment, and output files separately.

### Step 2: Virtual Environment Creation

```bash
python3 -m venv venv
source venv/bin/activate
```

**Purpose**: Isolate dependencies from system Python packages.

**Note**: The virtual environment must be activated for all subsequent steps.

### Step 3: Install PyTorch with CUDA 12.8 Support

```bash
pip install torch torchvision torchaudio
```

**Why CUDA 12.8**: PyTorch's CUDA 12.8 build is compatible with CUDA 13 detected by `nvidia-smi`. This is critical for GPU acceleration.

**Verification**: After installation, verify GPU access:
```python
import torch
print(torch.cuda.is_available())  # Should print True
print(torch.cuda.get_device_name(0))  # Should show RTX 3060
```

### Step 4: Install Kokoro Package

```bash
pip install kokoro
```

**Includes**: Core `kokoro` package with dependencies (`soundfile`, `misaki` for G2P).

### Step 5: Create Basic Synthesis Script

Create `pytorch_tts/synthesize.py`:

```python
import torch
import soundfile as sf
from kokoro import Kokoro

# Check CUDA availability
device = "cuda" if torch.cuda.is_available() else "cpu"
print(f"Using device: {device}")

# Initialize model
tts = Kokoro(device=device)

# Synthesize text
text = "Hello, this is a test of the Kokoro text-to-speech model."
speaker = "en-us-kathleen-low"

# Generate audio
output = tts.speech(text, speaker=speaker)
audio = output.get("audio")

if audio is not None:
    sample_rate = tts.config['sampling_rate']
    sf.write("output/output.wav", audio, sample_rate)
    print("Audio saved to output/output.wav")
else:
    print("Audio generation failed.")
```

**Purpose**: Minimal working example to verify GPU acceleration and model functionality.

### Step 6: Test Run

```bash
python synthesize.py
```

**Expected Output**:
- "Using device: cuda"
- "Audio saved to output/output.wav"
- Generated WAV file in `output/` directory

**Performance Check**: On RTX 3060, expect 36-96x real-time factor (i.e., generating 1 minute of audio in less than 1 second).

## Optional Enhancements

### Language Support (Japanese/Mandarin)

If needed, install additional language support:

```bash
# Japanese
pip install misaki[ja]

# Mandarin Chinese
pip install misaki[zh]
```

**Available Voices**:
- Japanese: `ja-jp-kokoro-low`
- Mandarin: Check HuggingFace model page for available speakers

### GPU Memory Optimization

If experiencing VRAM issues (unlikely with 12GB):

```python
# Use half precision (fp16)
tts = Kokoro(device="cuda", dtype=torch.float16)
```

**Memory Savings**: Reduces model footprint from ~330MB to ~165MB.
