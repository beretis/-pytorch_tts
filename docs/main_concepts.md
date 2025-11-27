# Main Concepts

This document explains key technical concepts used in the PyTorch TTS daemon implementation.

## Named Pipes (FIFO)

A **named pipe** (also called a **FIFO** - First In, First Out) is a Unix/Linux inter-process communication (IPC) mechanism that allows two separate processes to exchange data.

### Core Concept

Think of it as a **virtual file that acts as a communication channel**:

```
Process A → [Named Pipe] → Process B
(writes)     /tmp/tts-pipe    (reads)
```

### Key Characteristics

#### 1. **Persistent File-Like Object**
- Created in the filesystem: `/tmp/tts-pipe`
- Looks like a file but doesn't store data on disk
- Lives until explicitly deleted

#### 2. **Blocking Behavior**
```python
# Reader blocks until writer sends data
with open('/tmp/tts-pipe', 'r') as pipe:
    data = pipe.read()  # Waits here until someone writes
```

#### 3. **One-Way Communication**
- Data flows in one direction: writer → reader
- For two-way communication, you need two pipes

### How It's Used in the TTS Daemon

#### The Flow:
```
1. Daemon creates pipe: os.mkfifo('/tmp/tts-pipe')
2. Daemon reads (blocks): pipe.read()  # Waiting...
3. Client writes: echo "Hello" > /tmp/tts-pipe
4. Daemon receives "Hello" and processes it
5. Daemon loops back to step 2
```

#### Implementation:

**Daemon (synthesize.py):**
```python
# Creates the pipe
os.mkfifo('/tmp/tts-pipe')

# Blocks waiting for text
with open('/tmp/tts-pipe', 'r') as pipe:
    text = pipe.read()  # Waits here until client sends data
    synthesize(text)    # Then processes it
```

**Client (tts-speak.sh):**
```bash
# Sends clipboard text to daemon
echo "$(wl-paste)" > /tmp/tts-pipe  # Daemon wakes up and reads this
```

### Advantages for TTS Daemon

1. **Simple IPC** - No complex networking or sockets
2. **Automatic Queuing** - OS handles multiple writes
3. **Synchronization** - Reader blocks until data available
4. **Lightweight** - No data buffering on disk
5. **Security** - Unix file permissions control access

### Comparison to Alternatives

| Method | Complexity | Use Case |
|--------|-----------|----------|
| **Named Pipe** | Simple | Local, one-way, text data |
| Regular Pipe | Simple | Parent-child processes only |
| Unix Socket | Medium | Bidirectional, structured data |
| TCP Socket | Complex | Network communication |
| Message Queue | Medium | Priority queuing, persistence |

For the TTS daemon, a named pipe is ideal because:
- ✅ Simple clipboard text → daemon communication
- ✅ One-way (client → daemon)
- ✅ Local machine only
- ✅ Minimal overhead

### System Visualization

```
┌─────────────────┐
│  Hyprland       │
│  (Super+Shift+S)│
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ tts-speak.sh    │
│ wl-paste >pipe  │
└────────┬────────┘
         │
         ▼ Named Pipe: /tmp/tts-pipe
┌─────────────────┐
│ TTS Daemon      │
│ reads from pipe │
│ → synthesize    │
│ → play audio    │
└─────────────────┘
```

This is a classic Unix design pattern: simple, robust, and exactly what you need for triggering TTS from anywhere in your Hyprland environment.













