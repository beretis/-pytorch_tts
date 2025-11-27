# Plan: Stdin Input and Immediate Audio Playback

## Overview

Modify `synthesize.py` to accept text from stdin and immediately play generated audio through the system audio output, rather than only saving to a file.

## Current Implementation

**File:** `synthesize.py`

- Hardcoded text input (line 15)
- Generates audio via KPipeline
- Saves audio to `output/output.wav`
- No audio playback capability

## Goals

1. Accept text from stdin (pipe or interactive input)
2. Play audio immediately after generation
3. Optional: Save to file as backup/debug feature
4. Maintain GPU performance (36-96x real-time factor)
5. Support command-line arguments for configuration

## Implementation Steps

### 1. Add Audio Playback Library

**Option A: sounddevice (Recommended)**
- Modern, cross-platform Python library
- Direct numpy array support
- Non-blocking playback possible
- Install: `pip install sounddevice`

**Option B: System Command (Fallback)**
- Use `aplay` (ALSA, built into Arch Linux)
- Write to temp file, play via subprocess
- No additional Python dependencies needed

**Decision:** Use `sounddevice` as primary method with graceful fallback to `aplay` if not available.

### 2. Stdin Input Handling

**Modes:**
- **Piped input:** `echo "text" | python synthesize.py`
- **Interactive mode:** `python synthesize.py` (read from terminal)
- **File input:** `cat file.txt | python synthesize.py`

**Implementation:**
```python
import sys

# Check if stdin has piped data
if not sys.stdin.isatty():
    # Piped input
    text = sys.stdin.read().strip()
else:
    # Interactive input
    text = input("Enter text to synthesize: ")
```

### 3. Command-Line Arguments

Add argparse for configuration:

**Arguments:**
- `--voice NAME` - Voice selection (default: "af_heart")
- `--save PATH` - Save audio to file (optional)
- `--no-play` - Disable playback, only save
- `--list-voices` - List available voices
- `--device cuda|cpu` - Force device selection

**Example usage:**
```bash
# Interactive mode
python synthesize.py --voice af_heart

# Piped mode
echo "Hello world" | python synthesize.py

# Save + play
cat text.txt | python synthesize.py --save output.wav

# Only save, no playback
echo "Test" | python synthesize.py --save out.wav --no-play
```

### 4. Audio Playback Implementation

**Using sounddevice:**
```python
import sounddevice as sd

# After concatenating audio segments
full_audio = np.concatenate(audio_segments)
sample_rate = 24000

# Play audio (blocking)
sd.play(full_audio, sample_rate)
sd.wait()  # Wait until playback finishes
```

**Fallback to aplay:**
```python
import subprocess
import tempfile

# Write to temporary WAV file
with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as tmp:
    sf.write(tmp.name, full_audio, sample_rate)

    # Play with aplay
    subprocess.run(['aplay', tmp.name], check=True)

    # Clean up
    os.unlink(tmp.name)
```

### 5. Code Structure

**Proposed structure:**
```python
def load_pipeline(device=None):
    """Initialize and return KPipeline"""

def synthesize_text(pipeline, text, voice):
    """Generate audio from text, return numpy array"""

def play_audio(audio, sample_rate):
    """Play audio using sounddevice or aplay fallback"""

def save_audio(audio, sample_rate, filepath):
    """Save audio to WAV file"""

def get_input_text():
    """Read text from stdin or interactive input"""

def main():
    """Main entry point with argument parsing"""
```

### 6. Error Handling

**Handle:**
- Empty stdin input
- Audio device not available
- CUDA out of memory
- Invalid voice name
- File write permissions

**Example:**
```python
try:
    sd.play(full_audio, sample_rate)
    sd.wait()
except Exception as e:
    print(f"Playback failed: {e}", file=sys.stderr)
    print("Falling back to aplay...", file=sys.stderr)
    # Try aplay fallback
```

### 7. Performance Considerations

**Streaming Playback (Future Enhancement):**
- Currently: Wait for all segments, then play
- Future: Play first segment while generating next
- Requires non-blocking playback + threading
- Reduces perceived latency

**Current approach:**
1. Read all stdin (blocking)
2. Generate all audio segments (streaming, ~1 second)
3. Concatenate segments
4. Play audio (blocking, duration-dependent)

**Note:** For typical sentences, total latency is acceptable (<2 seconds for 1 minute of speech).

### 8. Testing Checklist

- [ ] Interactive input mode works
- [ ] Piped input from echo works
- [ ] Piped input from file works
- [ ] Audio plays correctly on system speakers
- [ ] --save argument saves to correct path
- [ ] --no-play skips playback
- [ ] --voice changes voice correctly
- [ ] Empty input handled gracefully
- [ ] GPU acceleration still works
- [ ] Fallback to aplay works if sounddevice unavailable

## Dependencies to Add

Update `requirements.txt`:
```
sounddevice==0.5.1  # Audio playback
```

System dependencies (already installed on Arch):
- `alsa-utils` (provides aplay) - usually pre-installed
- `espeak-ng` (already required for Kokoro)

## Migration Path

**Phase 1: Basic stdin + playback**
- Add sounddevice dependency
- Implement stdin reading
- Implement basic playback
- Remove hardcoded text

**Phase 2: Command-line arguments**
- Add argparse
- Implement --voice, --save, --no-play
- Add help text

**Phase 3: Polish**
- Add error handling
- Implement aplay fallback
- Add --list-voices
- Update CLAUDE.md documentation

## Example Usage Scenarios

### Scenario 1: Quick Read-Out
```bash
echo "The meeting starts at 3 PM" | python synthesize.py
# Audio plays immediately
```

### Scenario 2: Interactive Session
```bash
python synthesize.py --voice af_heart
# Prompts: "Enter text to synthesize: "
# User types text, audio plays
```

### Scenario 3: Save for Later
```bash
cat announcement.txt | python synthesize.py --save output/announcement.wav
# Plays audio AND saves to file
```

### Scenario 4: Batch Processing (No Playback)
```bash
for file in texts/*.txt; do
  cat "$file" | python synthesize.py --save "output/$(basename "$file" .txt).wav" --no-play
done
```

## Potential Issues and Solutions

**Issue 1: Audio choppy/delayed**
- Solution: Check GPU is being used (not CPU)
- Verify: `nvidia-smi` shows GPU activity

**Issue 2: No sound output**
- Solution: Check ALSA/PulseAudio settings
- Fallback: Use --save and play manually with `aplay`

**Issue 3: Multiple users/sessions**
- Solution: Each user runs in their venv
- Audio device should support multiple streams

**Issue 4: Long text causing delays**
- Solution: Split text into sentences (future enhancement)
- Current: Acceptable for paragraph-length inputs

## Success Criteria

✓ Can pipe text from echo/cat and hear immediate audio output
✓ Latency <3 seconds for typical sentences
✓ GPU performance maintained (36-96x real-time)
✓ Works with Arch Linux audio stack (ALSA/PulseAudio)
✓ Graceful fallback if playback fails

## Implementation Priority

1. **High Priority:**
   - Stdin input (blocking)
   - sounddevice playback
   - Basic error handling

2. **Medium Priority:**
   - Command-line arguments
   - --save option
   - --voice selection

3. **Low Priority:**
   - --list-voices
   - aplay fallback
   - Streaming playback (future)

## Estimated Implementation Time

- Phase 1: 30 minutes (core functionality)
- Phase 2: 20 minutes (CLI arguments)
- Phase 3: 20 minutes (polish + testing)

Total: ~1 hour of development + testing
