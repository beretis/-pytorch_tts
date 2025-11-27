# Plan: Daemon Mode + Streaming Playback

## Overview

Implement two major features for synthesize.py:
1. **Daemon Mode**: Background service that accepts text from a named pipe
2. **Streaming Playback**: Play audio segments as they're generated (no waiting)

Combined, these features enable:
- Send clipboard text from anywhere in the system (via hotkey)
- Immediate audio feedback (no waiting for full generation)
- Persistent TTS service (no startup delay)

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    User Interaction Layer                    │
├─────────────────────────────────────────────────────────────┤
│  Hyprland Hotkey (Super+Shift+S)                            │
│         │                                                     │
│         ▼                                                     │
│  tts-speak.sh (Client Script)                               │
│    • Gets clipboard: wl-paste                               │
│    • Sends to pipe: echo > /tmp/tts-pipe                    │
└─────────────────────────┬───────────────────────────────────┘
                          │
                          ▼ (Named Pipe)
┌─────────────────────────────────────────────────────────────┐
│                    TTS Daemon Process                        │
├─────────────────────────────────────────────────────────────┤
│  Main Thread (Daemon Loop)                                  │
│    • Signal handlers (SIGTERM, SIGINT)                      │
│    • PID file management                                     │
│    • Read from named pipe (blocking)                         │
│    • Spawn synthesis for each request                        │
│         │                                                     │
│         ▼                                                     │
│  Generation Thread                                           │
│    • Pipeline generates audio segments                       │
│    • Put segments in queue                                   │
│         │                                                     │
│         ▼                                                     │
│  Playback Thread                                             │
│    • Get segments from queue                                 │
│    • Play immediately (streaming)                            │
└─────────────────────────────────────────────────────────────┘
```

## Feature 1: Daemon Mode

### Core Components

#### 1. Named Pipe (FIFO)
```python
PIPE_PATH = "/tmp/tts-pipe"
PID_FILE = "/tmp/tts-daemon.pid"

# Create named pipe
if not os.path.exists(PIPE_PATH):
    os.mkfifo(PIPE_PATH)
```

**Behavior:**
- Pipe persists across client connections
- Blocking reads: daemon waits for input
- Multiple writes are queued by OS

#### 2. Signal Handling
```python
import signal

def signal_handler(sig, frame):
    """Graceful shutdown on SIGTERM/SIGINT"""
    print(f"\nReceived signal {sig}, shutting down...")
    cleanup()
    sys.exit(0)

signal.signal(signal.SIGTERM, signal_handler)
signal.signal(signal.SIGINT, signal_handler)
```

**Signals to handle:**
- `SIGTERM` (15): Normal termination request (kill)
- `SIGINT` (2): Interrupt from keyboard (Ctrl+C)

#### 3. PID File Management
```python
def write_pid_file():
    with open(PID_FILE, 'w') as f:
        f.write(str(os.getpid()))

def cleanup():
    """Remove pipe and PID file on exit"""
    if os.path.exists(PIPE_PATH):
        os.remove(PIPE_PATH)
    if os.path.exists(PID_FILE):
        os.remove(PID_FILE)
```

#### 4. Daemon Main Loop
```python
def daemon_loop():
    print(f"TTS Daemon started (PID: {os.getpid()})")
    print(f"Listening on {PIPE_PATH}")

    # Load model once (stays in memory)
    pipeline = load_pipeline()

    while True:
        try:
            # Block until client writes
            with open(PIPE_PATH, 'r') as pipe:
                text = pipe.read().strip()

                if text:
                    print(f"[{datetime.now()}] Received: {text[:50]}...")
                    synthesize_and_play_streaming(pipeline, text, args.voice, args.speed)
        except Exception as e:
            print(f"Error: {e}", file=sys.stderr)
            # Continue running even if one request fails
```

**Key design decisions:**
- Model stays loaded in memory (fast subsequent requests)
- Each request is processed synchronously (no queue yet)
- Errors don't crash the daemon
- Pipe is reopened for each request (allows multiple clients)

### Client Script

**tts-speak.sh** (sends clipboard to daemon):
```bash
#!/bin/bash
# Get clipboard content (Wayland)
text=$(wl-paste 2>/dev/null)

if [ -z "$text" ]; then
    notify-send "TTS" "Clipboard is empty"
    exit 1
fi

# Check if daemon is running
if [ ! -p /tmp/tts-pipe ]; then
    notify-send "TTS" "Daemon not running"
    exit 1
fi

# Send to daemon
echo "$text" > /tmp/tts-pipe

# Optional: notification
notify-send "TTS" "Speaking clipboard text"
```

### Helper Scripts

**tts-start.sh** (start daemon):
```bash
#!/bin/bash
cd /home/beretis/work/friendly_macaw/pytorch_tts
source venv/bin/activate
python synthesize.py --daemon &
echo "TTS daemon started"
```

**tts-stop.sh** (stop daemon):
```bash
#!/bin/bash
if [ -f /tmp/tts-daemon.pid ]; then
    kill $(cat /tmp/tts-daemon.pid)
    echo "TTS daemon stopped"
else
    echo "Daemon not running"
    exit 1
fi
```

**tts-status.sh** (check status):
```bash
#!/bin/bash
if [ -f /tmp/tts-daemon.pid ]; then
    pid=$(cat /tmp/tts-daemon.pid)
    if ps -p $pid > /dev/null 2>&1; then
        echo "TTS daemon running (PID: $pid)"
        exit 0
    else
        echo "Stale PID file (daemon not running)"
        exit 1
    fi
else
    echo "TTS daemon not running"
    exit 1
fi
```

## Feature 2: Streaming Playback

### Problem with Current Approach

**Current (Buffered):**
```
Generate Seg1 → Generate Seg2 → Generate Seg3 → Concatenate → Play All
                                                  ↑
                                            User waits here
```

**Timeline:**
- 0-1.0s: Generate all segments
- 1.0-1.1s: Concatenate
- 1.1-15s: Play audio (14 seconds of speech)
- **Perceived latency: 1+ second before audio starts**

### Streaming Solution

**Streaming:**
```
Generate Seg1 → Generate Seg2 → Generate Seg3
     ↓               ↓               ↓
  Play Seg1     Play Seg2       Play Seg3
     ↑
User hears audio immediately
```

**Timeline:**
- 0-0.1s: Generate first segment
- 0.1s: **User hears audio start** ←
- 0.1-5s: First segment plays while next segments generate
- **Perceived latency: ~100ms**

### Threading Architecture

We need 2 threads:
1. **Generator Thread**: Produces audio segments
2. **Playback Thread**: Consumes and plays segments

**Communication:** Thread-safe queue

```python
import queue
import threading

# Shared queue between threads
audio_queue = queue.Queue(maxsize=5)  # Buffer 5 segments max
```

### Implementation

#### 1. Generator Thread
```python
def generator_thread(pipeline, text, voice, speed, audio_queue, stop_event):
    """Generate audio segments and put in queue"""
    try:
        generator = pipeline(text, voice=voice, speed=speed)

        for i, (graphemes, phonemes, audio) in enumerate(generator):
            if stop_event.is_set():
                break

            print(f"  Generated segment {i}: {len(audio)} samples")

            # Put in queue (blocks if queue is full)
            audio_queue.put(audio)

        # Signal end of generation
        audio_queue.put(None)

    except Exception as e:
        print(f"Generator error: {e}", file=sys.stderr)
        audio_queue.put(None)
```

#### 2. Playback Thread
```python
def playback_thread(audio_queue, sample_rate, stop_event):
    """Get segments from queue and play immediately"""
    try:
        while not stop_event.is_set():
            # Get next segment (blocks if queue is empty)
            audio = audio_queue.get(timeout=1)

            if audio is None:
                # End of stream signal
                break

            # Play immediately (non-blocking start, but wait for finish)
            sd.play(audio, samplerate=sample_rate)
            sd.wait()

            audio_queue.task_done()

    except queue.Empty:
        # Timeout, check stop_event
        pass
    except Exception as e:
        print(f"Playback error: {e}", file=sys.stderr)
```

#### 3. Orchestration Function
```python
def synthesize_and_play_streaming(pipeline, text, voice, speed):
    """Coordinate generation and playback threads"""
    audio_queue = queue.Queue(maxsize=5)
    stop_event = threading.Event()
    sample_rate = 24000

    # Start threads
    gen_thread = threading.Thread(
        target=generator_thread,
        args=(pipeline, text, voice, speed, audio_queue, stop_event)
    )
    play_thread = threading.Thread(
        target=playback_thread,
        args=(audio_queue, sample_rate, stop_event)
    )

    gen_thread.start()
    play_thread.start()

    try:
        # Wait for both to complete
        gen_thread.join()
        play_thread.join()
    except KeyboardInterrupt:
        # Stop both threads gracefully
        stop_event.set()
        gen_thread.join(timeout=2)
        play_thread.join(timeout=2)
```

### Threading Considerations

#### Queue Size
```python
audio_queue = queue.Queue(maxsize=5)
```

**Why limit queue size?**
- Prevents generator from running too far ahead
- Controls memory usage
- If queue fills, generator blocks (back-pressure)

**Trade-offs:**
- Too small (1-2): Risk of playback gaps if generation stutters
- Too large (20+): High memory usage, defeats streaming purpose
- Sweet spot: 3-5 segments

#### Thread Safety
- `queue.Queue` is thread-safe (built-in locks)
- `threading.Event` for stop signaling
- No shared mutable state between threads
- Each thread handles its own errors

#### Stop Event
```python
stop_event = threading.Event()

# In threads:
if stop_event.is_set():
    break

# To stop:
stop_event.set()
```

**Used for:**
- Graceful shutdown on Ctrl+C
- Stopping playback when daemon receives new request
- Cleanup on errors

### Performance Analysis

#### Memory Usage
**Buffered approach:**
- Store all segments: ~50MB for 1 minute of audio
- Peak usage: Generation complete

**Streaming approach:**
- Queue holds max 5 segments: ~5MB
- Constant memory usage

#### Latency
**Buffered:**
- Time to first audio: ~1 second (full generation)

**Streaming:**
- Time to first audio: ~100-200ms (first segment)
- 5-10x improvement in perceived responsiveness

#### CPU/GPU
- No difference (same generation workload)
- Threads don't compete (I/O vs compute)

## Combined Feature Integration

### Command-line Interface

```bash
# Normal mode (current behavior)
python synthesize.py

# Daemon mode (new)
python synthesize.py --daemon

# Daemon with options
python synthesize.py --daemon --voice af_bella --speed 1.2
```

### Argument Parser Updates

```python
parser.add_argument('--daemon', action='store_true',
                    help='Run as background daemon, reading from named pipe')
parser.add_argument('--no-streaming', action='store_true',
                    help='Disable streaming playback (buffer all audio first)')
```

### Mode Selection Logic

```python
def main():
    args = parser.parse_args()

    if args.daemon:
        # Daemon mode: persistent service
        setup_daemon()
        daemon_loop(args)
    else:
        # Normal mode: one-shot synthesis
        text = get_input_text()
        pipeline = load_pipeline()

        if args.no_streaming:
            synthesize_and_play_buffered(pipeline, text, args.voice, args.speed)
        else:
            synthesize_and_play_streaming(pipeline, text, args.voice, args.speed)
```

## Implementation Steps

### Phase 1: Streaming Playback (Standalone)
**Duration: 30-40 minutes**

1. ✓ Add threading imports
2. ✓ Implement `generator_thread()` function
3. ✓ Implement `playback_thread()` function
4. ✓ Implement `synthesize_and_play_streaming()` orchestration
5. ✓ Add `--no-streaming` flag for testing/comparison
6. ✓ Test with various text lengths

**Testing:**
```bash
# Test streaming
echo "This is a long sentence that should start playing before generation completes" | python synthesize.py

# Compare with buffered
echo "Same text" | python synthesize.py --no-streaming
```

### Phase 2: Daemon Mode (Standalone)
**Duration: 30-40 minutes**

1. ✓ Add signal handling (SIGTERM, SIGINT)
2. ✓ Implement PID file management
3. ✓ Create named pipe setup
4. ✓ Implement daemon main loop
5. ✓ Add `--daemon` flag
6. ✓ Test daemon start/stop/status

**Testing:**
```bash
# Start daemon
python synthesize.py --daemon

# Send test (another terminal)
echo "Hello world" > /tmp/tts-pipe

# Stop daemon
kill $(cat /tmp/tts-daemon.pid)
```

### Phase 3: Integration
**Duration: 20-30 minutes**

1. ✓ Combine streaming with daemon mode
2. ✓ Ensure daemon uses streaming by default
3. ✓ Test daemon responsiveness
4. ✓ Verify memory doesn't grow over time

### Phase 4: Client Scripts
**Duration: 20 minutes**

1. ✓ Create `tts-start.sh`
2. ✓ Create `tts-stop.sh`
3. ✓ Create `tts-status.sh`
4. ✓ Create `tts-speak.sh` (clipboard integration)
5. ✓ Make scripts executable

### Phase 5: Hyprland Integration
**Duration: 10 minutes**

1. ✓ Add keybinding to `~/.config/hypr/hyprland.conf`
2. ✓ Test hotkey triggers TTS
3. ✓ Add to autostart (optional)

**Hyprland config snippet:**
```conf
# TTS from clipboard
bind = SUPER SHIFT, S, exec, /home/beretis/work/friendly_macaw/pytorch_tts/tts-speak.sh
```

### Phase 6: Polish & Documentation
**Duration: 20 minutes**

1. ✓ Add logging (optional)
2. ✓ Improve error messages
3. ✓ Update CLAUDE.md
4. ✓ Create user documentation (README-daemon.md)

## Error Handling

### Daemon Mode Errors

**Pipe already exists (daemon already running):**
```python
if os.path.exists(PID_FILE):
    with open(PID_FILE) as f:
        pid = int(f.read().strip())
    if psutil.Process(pid).is_running():
        print(f"Daemon already running (PID: {pid})")
        sys.exit(1)
```

**Model loading fails:**
```python
try:
    pipeline = load_pipeline()
except Exception as e:
    print(f"Failed to load model: {e}")
    cleanup()
    sys.exit(1)
```

**Pipe read errors:**
```python
try:
    with open(PIPE_PATH, 'r') as pipe:
        text = pipe.read().strip()
except IOError as e:
    print(f"Pipe read error: {e}", file=sys.stderr)
    continue  # Keep daemon running
```

### Streaming Mode Errors

**Playback device unavailable:**
```python
try:
    sd.play(audio, samplerate=sample_rate)
    sd.wait()
except sd.PortAudioError as e:
    print(f"Audio device error: {e}")
    # Could fall back to saving to file
```

**Generation fails mid-stream:**
```python
try:
    for segment in generator:
        audio_queue.put(segment)
except Exception as e:
    print(f"Generation error: {e}")
    audio_queue.put(None)  # Signal end to playback thread
```

**Queue timeout:**
```python
try:
    audio = audio_queue.get(timeout=5)
except queue.Empty:
    print("Generation timeout, aborting")
    break
```

## Testing Strategy

### Unit Tests

**Test streaming vs buffered (latency):**
```python
import time

start = time.time()
synthesize_and_play_streaming(pipeline, text, voice, speed)
streaming_time = time.time() - start

start = time.time()
synthesize_and_play_buffered(pipeline, text, voice, speed)
buffered_time = time.time() - start

print(f"Streaming: {streaming_time:.2f}s")
print(f"Buffered: {buffered_time:.2f}s")
```

**Test daemon lifecycle:**
```bash
# Start
./tts-start.sh
sleep 2
./tts-status.sh  # Should show running

# Send request
echo "Test" > /tmp/tts-pipe

# Stop
./tts-stop.sh
sleep 1
./tts-status.sh  # Should show not running
```

### Integration Tests

**Test rapid requests:**
```bash
for i in {1..10}; do
    echo "Request $i" > /tmp/tts-pipe
    sleep 0.5
done
# Should handle all without crashing
```

**Test long text:**
```bash
cat long-document.txt | python synthesize.py
# Should start playing quickly, not buffer entire document
```

**Test clipboard integration:**
```bash
# Copy some text
wl-copy "Hello from clipboard"

# Trigger hotkey (Super+Shift+S)
# Should hear audio immediately
```

## Performance Benchmarks

### Expected Results

**Startup (daemon mode):**
- Model load: 2-5 seconds (one time)
- Subsequent requests: instant (model in memory)

**Latency (streaming vs buffered):**
- Short text (1 sentence): 100ms vs 500ms
- Medium text (paragraph): 150ms vs 1000ms
- Long text (page): 200ms vs 3000ms

**Memory (daemon running idle):**
- Base: ~800MB (model + PyTorch)
- Per request (streaming): +5MB (queue)
- Per request (buffered): +50MB (full audio)

**Throughput:**
- Generation: 36-96x real-time (unchanged)
- Streaming overhead: <5% (negligible)

## Future Enhancements

### Priority Queue
**Feature:** Handle multiple concurrent requests
**Implementation:** Replace simple pipe reads with queue management
**Benefit:** Multiple clients can send requests simultaneously

### Request Cancellation
**Feature:** Cancel current playback when new request arrives
**Implementation:** Stop event signals threads to abort
**Benefit:** More responsive to rapid requests

### Voice Caching
**Feature:** Pre-load multiple voice models
**Implementation:** Dictionary of loaded pipelines
**Benefit:** Instant voice switching

### Web Interface
**Feature:** HTTP API for remote requests
**Implementation:** Flask/FastAPI server wrapping daemon
**Benefit:** Control from phone/browser

### Streaming Protocol
**Feature:** Real-time segment delivery to clients
**Implementation:** WebSocket streaming
**Benefit:** Network TTS service

## Success Criteria

### Daemon Mode
- ✓ Daemon starts and stops cleanly
- ✓ Survives individual request errors
- ✓ Memory usage stays constant over time
- ✓ PID file correctly managed
- ✓ Signals handled gracefully

### Streaming Playback
- ✓ Audio starts within 200ms for typical text
- ✓ No gaps between segments
- ✓ Memory usage bounded (doesn't grow with text length)
- ✓ Threads shut down cleanly

### Integration
- ✓ Hotkey triggers TTS from clipboard
- ✓ Works across all applications (Hyprland-wide)
- ✓ Response feels "instant" (<300ms perceived)
- ✓ No audio artifacts or quality degradation

## Risk Mitigation

**Risk:** Daemon crashes and leaves stale PID file
**Mitigation:** tts-start.sh checks if PID is actually running

**Risk:** Pipe writes block if daemon not reading
**Mitigation:** Client script checks pipe exists before writing

**Risk:** Threading deadlocks
**Mitigation:** Timeouts on queue operations, stop event for cleanup

**Risk:** Audio device locked by another process
**Mitigation:** Clear error message, daemon continues running

## Rollback Plan

If issues arise, features can be disabled independently:

```bash
# Disable streaming, keep daemon
python synthesize.py --daemon --no-streaming

# Disable daemon, keep streaming
echo "text" | python synthesize.py

# Disable both (original behavior)
echo "text" | python synthesize.py --no-streaming
```

## Estimated Total Time

- Phase 1 (Streaming): 30-40 min
- Phase 2 (Daemon): 30-40 min
- Phase 3 (Integration): 20-30 min
- Phase 4 (Scripts): 20 min
- Phase 5 (Hyprland): 10 min
- Phase 6 (Polish): 20 min

**Total: 2-3 hours development + testing**

## Dependencies

**New Python packages:** None (using stdlib threading/queue)

**System tools needed:**
- `wl-paste` (wayland clipboard) - usually installed
- `notify-send` (notifications) - optional

**Verify installed:**
```bash
which wl-paste notify-send
```

## Questions to Resolve

1. **Queue size:** 5 segments seems reasonable, adjust if needed?
2. **Timeout values:** 1s for queue.get(), 5s for generation timeout?
3. **Logging:** Add to file or just stdout?
4. **Autostart:** Should daemon start with Hyprland session?
5. **Multiple voices:** Support voice switching without daemon restart?

Ready to implement when you approve this plan!
