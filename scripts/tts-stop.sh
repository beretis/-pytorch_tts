#!/bin/bash
# Stop current TTS playback
# Usage: ./tts-stop.sh

CONTROL_PIPE="/tmp/tts-control"

# Check if control pipe exists
if [ ! -e "$CONTROL_PIPE" ]; then
    notify-send "TTS Error" "TTS daemon is not running" -u critical
    exit 1
fi

# Send STOP command
echo "STOP" > "$CONTROL_PIPE"

# Optional: Show notification
notify-send "TTS" "Playback stopped" -u low
