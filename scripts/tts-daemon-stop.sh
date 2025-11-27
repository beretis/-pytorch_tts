#!/bin/bash
# Stop TTS daemon
# Usage: ./tts-daemon-stop.sh

PID_FILE="/tmp/tts-pipe.pid"

# Check if daemon is running
if [ ! -e "$PID_FILE" ]; then
    notify-send "TTS" "Daemon is not running" -u normal
    exit 0
fi

PID=$(cat "$PID_FILE")

# Kill daemon
if kill "$PID" 2>/dev/null; then
    notify-send "TTS" "Daemon stopped (PID: $PID)" -u low
else
    notify-send "TTS Error" "Failed to stop daemon" -u critical
fi
