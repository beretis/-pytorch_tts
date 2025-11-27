#!/bin/bash
# Start TTS daemon
# Usage: ./tts-daemon-start.sh

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
VENV_PATH="$PROJECT_DIR/venv"
PID_FILE="/tmp/tts-pipe.pid"

# Check if daemon is already running
if [ -e "$PID_FILE" ]; then
    PID=$(cat "$PID_FILE")
    # Check if process is still running: kill -0 sends signal 0 (null signal) which doesn't kill
    # the process but checks if it exists and is accessible. 2>/dev/null suppresses error output.
    if kill -0 "$PID" 2>/dev/null; then
        notify-send "TTS" "Daemon already running (PID: $PID)" -u normal
        exit 0
    fi
fi

# Start daemon in background
cd "$PROJECT_DIR"
source "$VENV_PATH/bin/activate"
# nohup (no hang up) runs the command immune to hangups, allowing it to continue running
# even after the terminal is closed. Output is redirected to /tmp/tts-daemon.log and the
# process runs in the background (&)
nohup python synthesize.py --daemon --speed 1.3 > /tmp/tts-daemon.log 2>&1 &

# Wait a bit for startup
sleep 10 

# Check if it started successfully
if [ -e "$PID_FILE" ]; then
    PID=$(cat "$PID_FILE")
    notify-send "TTS" "Daemon started (PID: $PID)" -u low
else
    notify-send "TTS Error" "Failed to start daemon" -u critical
fi
