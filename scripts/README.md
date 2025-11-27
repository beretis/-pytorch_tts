# TTS Hyprland Scripts

Scripts for controlling TTS daemon from Hyprland keybindings.

## Scripts

### Core Controls
- **tts-play-clipboard.sh** - Reads clipboard content and sends it to TTS daemon
- **tts-stop.sh** - Stops current TTS playback and clears queue

### Daemon Management
- **tts-daemon-start.sh** - Starts TTS daemon in background (1.5x speed)
- **tts-daemon-stop.sh** - Stops TTS daemon gracefully

## Setup

### 1. Add Keybindings to Hyprland

Add these lines to `~/.config/hypr/hyprland.conf`:

```bash
# TTS Controls
bind = $mainMod, F9, exec, /home/beretis/work/friendly_macaw/pytorch_tts/scripts/tts-play-clipboard.sh
bind = $mainMod, F10, exec, /home/beretis/work/friendly_macaw/pytorch_tts/scripts/tts-stop.sh
```

Or source the included config file:

```bash
source = /home/beretis/work/friendly_macaw/pytorch_tts/scripts/hyprland-keybindings.conf
```

### 2. Reload Hyprland Config

```bash
hyprctl reload
```

### 3. Start TTS Daemon

Either run manually:
```bash
cd /home/beretis/work/friendly_macaw/pytorch_tts
source venv/bin/activate
python synthesize.py --daemon --speed 1.5
```

Or use the startup script:
```bash
./scripts/tts-daemon-start.sh
```

### 4. Optional: Auto-start Daemon

To start daemon automatically with Hyprland, add to `~/.config/hypr/hyprland.conf`:

```bash
exec-once = /home/beretis/work/friendly_macaw/pytorch_tts/scripts/tts-daemon-start.sh
```

## Usage

1. **Copy text to clipboard** (select and Ctrl+C)
2. **Press Super+F9** to play clipboard content
3. **Press Super+F10** to stop playback

## Keybindings

| Key | Action |
|-----|--------|
| `Super+F9` | Play clipboard content via TTS |
| `Super+F10` | Stop current TTS playback |

## Requirements

- `wl-paste` (Wayland clipboard utility)
- `notify-send` (desktop notifications)
- TTS daemon running in background

## Troubleshooting

**No sound:**
- Check if daemon is running: `ps aux | grep synthesize.py`
- Check daemon logs: `tail -f /tmp/tts-daemon.log`

**"Daemon is not running" notification:**
- Start daemon: `./scripts/tts-daemon-start.sh`
- Or manually: `python synthesize.py --daemon --speed 1.5`

**Clipboard empty:**
- Make sure you copied text before pressing Super+F9
- Test clipboard: `wl-paste`
