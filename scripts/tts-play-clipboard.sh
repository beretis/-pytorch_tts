#!/bin/bash
# Play TTS from clipboard content
# Usage: ./tts-play-clipboard.sh
# Compatible with Linux (X11/Wayland) and macOS

PIPE_PATH="/tmp/tts-pipe"

# Detect OS and set appropriate commands
OS="$(uname -s)"

# Function to send notifications (cross-platform)
send_notification() {
    local title="$1"
    local message="$2"
    local urgency="${3:-normal}"  # low, normal, critical

    case "$OS" in
        Darwin)
            # macOS: Use osascript for notifications
            osascript -e "display notification \"$message\" with title \"$title\""
            ;;
        Linux)
            # Linux: Use notify-send if available
            if command -v notify-send &> /dev/null; then
                notify-send "$title" "$message" -u "$urgency"
            fi
            ;;
    esac
}

# Function to get clipboard content (cross-platform)
get_clipboard() {
    case "$OS" in
        Darwin)
            # macOS: Use pbpaste
            pbpaste
            ;;
        Linux)
            # Linux: Try Wayland first, then X11
            if command -v wl-paste &> /dev/null; then
                wl-paste
            elif command -v xclip &> /dev/null; then
                xclip -o -selection clipboard
            elif command -v xsel &> /dev/null; then
                xsel -b
            else
                echo "Error: No clipboard tool found (wl-paste, xclip, or xsel)" >&2
                return 1
            fi
            ;;
        *)
            echo "Error: Unsupported operating system: $OS" >&2
            return 1
            ;;
    esac
}

# Check if daemon is running
if [ ! -e "$PIPE_PATH" ]; then
    send_notification "TTS Error" "TTS daemon is not running" "critical"
    exit 1
fi

# Get clipboard content
CLIPBOARD=$(get_clipboard)

# Check if clipboard retrieval was successful
if [ $? -ne 0 ]; then
    send_notification "TTS Error" "Failed to access clipboard"
    exit 1
fi

# Check if clipboard has content
if [ -z "$CLIPBOARD" ]; then
    send_notification "TTS Error" "Clipboard is empty" "normal"
    exit 1
fi

# Send to TTS daemon
echo "$CLIPBOARD" > "$PIPE_PATH"

# Show notification
send_notification "TTS" "Playing clipboard content" "low"
