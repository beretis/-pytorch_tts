# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is a PyTorch-based Text-to-Speech (TTS) project using the Kokoro 82M model for GPU-accelerated speech synthesis. The project targets an RTX 3060 GPU (12GB VRAM) and achieves 36-96x real-time performance factors.

**Key Technologies:**
- Kokoro 82M TTS model (82M parameters, ~165MB fp16)
- PyTorch 2.9.1 with CUDA 12.8 support
- American English language support (lang_code='a')
- 24kHz sample rate audio output

## Development Environment

**System Configuration:**
- GPU: NVIDIA RTX 3060 (12GB VRAM)
- OS: Arch Linux
- Python: 3.11.11
- Virtual environment: `venv/`

**Activate the virtual environment before running any commands:**
```bash
source venv/bin/activate
```

## Running the Synthesizer

The main synthesis script is `synthesize.py`. It uses the KPipeline API from the kokoro package:

```bash
python synthesize.py
```

**Output:** Generated audio is saved to `output/output.wav`

## Architecture

### KPipeline API

The core interface is `KPipeline` from the `kokoro` package:

```python
from kokoro import KPipeline

# Initialize pipeline
pipeline = KPipeline(
    lang_code='a',  # 'a' = American English
    device='cuda'   # Auto-selected if not specified
)

# Generate audio (returns a generator yielding tuples)
generator = pipeline(text, voice=voice_name)

# Each iteration yields: (graphemes, phonemes, audio_array)
for graphemes, phonemes, audio in generator:
    # audio is a numpy array of audio samples
    pass
```

**Important KPipeline details:**
- `lang_code='a'` is for American English
- Returns a generator that yields `(graphemes, phonemes, audio)` tuples
- Audio segments must be concatenated with `numpy.concatenate()`
- Sample rate is fixed at 24000 Hz
- Default repo: `hexgrad/Kokoro-82M` (HuggingFace)

### Voice Selection

Voices are specified by name (e.g., `"af_heart"` for female voices). The model supports 54+ voices across different languages, genders, and styles.

### Audio Processing Flow

1. **Input:** Text string
2. **G2P (Grapheme-to-Phoneme):** Text → phonemes via `misaki` package
3. **Model Inference:** Phonemes → audio segments (streaming)
4. **Concatenation:** Multiple audio segments → single numpy array
5. **Output:** WAV file written via `soundfile.write()`

## Key Dependencies

- `torch==2.9.1` - PyTorch with CUDA 12.8
- `kokoro==0.9.4` - Kokoro TTS model and pipeline
- `soundfile==0.13.1` - Audio I/O
- `misaki` - Multilingual G2P (included with kokoro)
- `espeak-ng` - System-level phoneme backend (install via `pacman -S espeak-ng`)

## Performance Characteristics

- **GPU Memory Usage:** ~500MB VRAM
- **Real-time Factor:** 36-96x (GPU) - generates 1 minute of audio in ~1 second
- **Model Loading Time:** 2-5 seconds
- **Precision:** fp32 by default (fp16 available for memory optimization)

## Common Patterns

### Streaming Audio Generation

The pipeline returns a generator for streaming synthesis:

```python
audio_segments = []
for graphemes, phonemes, audio in pipeline(text, voice=voice):
    audio_segments.append(audio)

full_audio = np.concatenate(audio_segments)
```

### Device Selection

CUDA is auto-selected if available. Explicit device control:

```python
pipeline = KPipeline(lang_code='a', device='cuda')  # Force CUDA
pipeline = KPipeline(lang_code='a', device='cpu')   # Force CPU
```

### Memory Optimization

For VRAM constraints (not needed on RTX 3060):

```python
# Use half precision (fp16) - reduces model from ~330MB to ~165MB
# This is handled at the model level, not pipeline level
```

## Output Format

Generated audio files are:
- Format: WAV (uncompressed PCM)
- Sample rate: 24000 Hz
- Channels: Mono
- Location: `output/` directory

## Testing and Validation

To verify GPU acceleration is working:

```python
import torch
print(f"CUDA available: {torch.cuda.is_available()}")
print(f"Device: {torch.cuda.get_device_name(0)}")
```

Expected output:
```
CUDA available: True
Device: NVIDIA GeForce RTX 3060
```

## Documentation References

- Official Kokoro GitHub: https://github.com/hexgrad/kokoro
- HuggingFace Model: https://huggingface.co/hexgrad/Kokoro-82M
- Setup Plan: `docs/setup_plan.md` (detailed implementation steps)
- Project Context: `docs/llmContext_pytorch.md`
