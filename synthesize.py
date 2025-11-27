import torch
import soundfile as sf
from kokoro import KPipeline
import signal
import sys
import numpy as np
import sounddevice as sd
import argparse
import queue
import threading
import os

PIPE_PATH = "/tmp/tts-pipe"
CONTROL_PIPE_PATH = "/tmp/tts-control"
PID_PATH = "/tmp/tts-pipe.pid"

def signal_handler(sig, frame):
    """Handle SIGTERM and SIGINT for graceful shutdown"""
    print(f"\n\nReceived signal {sig}, shutting down...")

    # Stop any currently playing audio immediately
    sd.stop()
    cleanup()
    sys.exit(0)

def cleanup():
    """Remove pipes and PID file on exit"""
    if os.path.exists(PIPE_PATH):
        os.remove(PIPE_PATH)
        print(f"Removed pipe: {PIPE_PATH}")

    if os.path.exists(CONTROL_PIPE_PATH):
        os.remove(CONTROL_PIPE_PATH)
        print(f"Removed control pipe: {CONTROL_PIPE_PATH}")

    if os.path.exists(PID_PATH):
        os.remove(PID_PATH)
        print(f"Removed PID file: {PID_PATH}")

def setup_daemon():
    """Initialize daemon: create pipes, write PID, setup signal handlers"""

    # Register signal handlers for graceful shutdown
    signal.signal(signal.SIGTERM, signal_handler)  # kill command
    signal.signal(signal.SIGINT, signal_handler)   # Ctrl+C

    # Create named pipe (FIFO) if it doesn't exist
    import stat
    for pipe_path in [PIPE_PATH, CONTROL_PIPE_PATH]:
        if os.path.exists(pipe_path):
            # Check if it's actually a pipe
            if not stat.S_ISFIFO(os.stat(pipe_path).st_mode):
                print(f"Error: {pipe_path} exists but is not a pipe")
                sys.exit(1)
            print(f"Using existing pipe: {pipe_path}")
        else:
            os.mkfifo(pipe_path)
            print(f"Created named pipe: {pipe_path}")

    # Write PID file so we can stop the daemon later
    with open(PID_PATH, 'w') as f:
        f.write(str(os.getpid()))
    print(f"PID file created: {PID_PATH} (PID: {os.getpid()})")

def control_listener(stop_event, audio_queue):
    """
    Listen for control commands on the control pipe.
    Currently supports: STOP
    """
    while True:
        try:
            # Open control pipe for reading (BLOCKS until someone writes)
            with open(CONTROL_PIPE_PATH, 'r') as pipe:
                command = pipe.read().strip().upper()

                if command == 'STOP':
                    from datetime import datetime
                    timestamp = datetime.now().strftime("%H:%M:%S")
                    print(f"[{timestamp}] STOP command received - canceling playback")

                    # Signal threads to stop
                    stop_event.set()

                    # Clear the audio queue
                    while not audio_queue.empty():
                        try:
                            audio_queue.get_nowait()
                        except queue.Empty:
                            break

                    # Stop any currently playing audio
                    sd.stop()

                    print(f"[{timestamp}] Playback stopped and queue cleared")

        except Exception as e:
            # Don't crash the control thread
            print(f"[Control Error] {e}", file=sys.stderr)

def daemon_loop(pipeline, voice, speed):
    """
    Main daemon loop: read from pipe, synthesize, play.
    Runs forever until killed.
    """
    print(f"\n{'='*60}")
    print(f"TTS Daemon started (PID: {os.getpid()})")
    print(f"Listening on {PIPE_PATH}")
    print(f"Voice: {voice}, Speed: {speed}x")
    print(f"Send text: echo 'Hello' > {PIPE_PATH}")
    print(f"Stop playback: echo 'STOP' > {CONTROL_PIPE_PATH}")
    print(f"Stop daemon: kill $(cat {PID_PATH})")
    print(f"{'='*60}\n")

    # Shared state for current playback
    current_stop_event = None
    current_audio_queue = None
    current_gen_thread = None
    current_play_thread = None

    while True:
        try:
            # Open pipe for reading (BLOCKS until someone writes)
            with open(PIPE_PATH, 'r') as pipe:
                text = pipe.read().strip()

                if text:
                    from datetime import datetime
                    timestamp = datetime.now().strftime("%H:%M:%S")
                    print(f"[{timestamp}] Received: {text[:50]}{'...' if len(text) > 50 else ''}")

                    # Create new stop event and queue for this playback
                    stop_event = threading.Event()
                    audio_queue = queue.Queue(maxsize=5)

                    # Start control listener thread
                    control_thread = threading.Thread(
                        target=control_listener,
                        args=(stop_event, audio_queue),
                        daemon=True
                    )
                    control_thread.start()

                    # Synthesize and play
                    synthesize_and_play_streaming(
                        pipeline, text, voice, speed,
                        stop_event=stop_event,
                        audio_queue=audio_queue
                    )

                    print(f"[{timestamp}] Completed\n")
                else:
                    print("[Warning] Received empty text, ignoring")

        except KeyboardInterrupt:
            # User pressed Ctrl+C
            print("\n\nShutting down...")
            break

        except Exception as e:
            # Don't crash on errors - keep daemon running
            print(f"[Error] {e}", file=sys.stderr)
            import traceback
            traceback.print_exc()
            print("Daemon continuing...\n")

    # Clean up on exit
    cleanup()

def generate_audio(pipeline, text, voice, speed, audio_queue, stop_signal):
    # Generate audio (returns a generator)
    generator = pipeline(text, voice=voice, speed=speed)
    try:
        for _, _, audio in generator:
            if stop_signal.is_set():
                break
            audio_queue.put(audio)
        audio_queue.put(None)
    except Exception as e:
        print("something went wrong")
        audio_queue.put(None)


def start_playing(audio_queue, stop_signal):
    sample_rate = 24000  # Kokoro uses 24kHz

    while True:
        if stop_signal.is_set():
            # Stop any currently playing audio
            sd.stop()
            break
        audio = audio_queue.get()
        if audio is None: break
        sd.play(audio, samplerate=sample_rate)
        sd.wait()
    return

def get_input_text():
    """Read text from stdin, it can be piped or prompt from interactive input"""
    #check if its piped
    if not sys.stdin.isatty(): #this is piped
        text = sys.stdin.read().strip()
        if not text:
            print("Error, the text is empty")
            sys.exit(1)
        return text
    else: #its piped
        try:
            text = input("Please insert text to be read\n")
            if not text:
                print("Error, the text is empty")
                sys.exit(1) 
            return text
        except EOFError:
        # User pressed ctrl+d
            print("No input provided")
            sys.exit(1)
        

def synthesize_and_play_streaming(pipeline, text, voice, speed, stop_event=None, audio_queue=None):
      """
      Coordinate generation and playback threads for streaming audio.

      This function creates two threads that run simultaneously:
      - Generator thread: Creates audio segments and puts them in a queue
      - Playback thread: Takes segments from queue and plays them immediately

      Args:
          pipeline: Loaded Kokoro pipeline (the model)
          text: Text to synthesize
          voice: Voice name (e.g., 'af_heart')
          speed: Playback speed multiplier
          stop_event: Optional threading.Event for external stop control
          audio_queue: Optional queue.Queue for external queue access
      """
      # Create the communication channel between threads (or use provided one)
      # maxsize=5 means queue can hold 5 segments max (prevents using too much memory)
      if audio_queue is None:
          audio_queue = queue.Queue(maxsize=5)

      # Create the stop signal for graceful shutdown (or use provided one)
      # threading.Event() is like a flag that threads can check
      # When set, both threads will stop gracefully
      if stop_event is None:
          stop_event = threading.Event()

      # Create the generator thread
      # target= specifies which function to run
      # args= passes arguments to that function (must be a tuple!)
      gen_thread = threading.Thread(
          target=generate_audio,
          args=(pipeline, text, voice, speed, audio_queue, stop_event)
      )

      # Create the playback thread
      play_thread = threading.Thread(
          target=start_playing,
          args=(audio_queue, stop_event)
      )

      # Start both threads
      # After .start(), both threads run simultaneously!
      # Generator produces segments while playback consumes them
      gen_thread.start()
      play_thread.start()

      try:
          # Wait for both threads to complete
          # .join() blocks until the thread finishes
          # This keeps the main thread alive until both workers are done
          gen_thread.join()
          play_thread.join()

      except KeyboardInterrupt:
          # User pressed Ctrl+C - handle gracefully
          print("\n\nStopping playback...")

          # Signal both threads to stop
          stop_event.set()

          # Wait for them to clean up (with timeout to prevent hanging)
          gen_thread.join(timeout=2)
          play_thread.join(timeout=2)

          print("Stopped.")


# Main execution
if __name__ == "__main__":
    # Parse command-line arguments
    parser = argparse.ArgumentParser(description='Text-to-Speech synthesis using Kokoro')
    parser.add_argument('--voice', type=str, default='af_heart',
                        help='Voice to use for synthesis (default: af_heart)')
    parser.add_argument('--speed', type=float, default=1.0,
                        help='Playback speed multiplier (default: 1.0, e.g., 1.5 for 1.5x speed)')
    parser.add_argument('--save', action='store_true',
                        help='Save audio to file instead of playing')
    parser.add_argument('--output', type=str, default='output/output.wav',
                        help='Output file path (default: output/output.wav)')
    parser.add_argument('--daemon', action='store_true',
                        help='Run as background daemon, reading from named pipe')

    args = parser.parse_args()

    if args.daemon:
        # ===== DAEMON MODE =====
        # Load model once, loop forever reading from pipe
        print("Starting TTS daemon...")

        # Check CUDA
        device = "cuda" if torch.cuda.is_available() else "cpu"
        print(f"Using device: {device}")

        # Load model once (stays in memory)
        print("Loading Kokoro model...")
        pipeline = KPipeline(lang_code='a')
        print("Model loaded successfully!")

        # Setup daemon infrastructure (pipe, PID file, signals)
        setup_daemon()

        # Start the daemon loop (runs forever)
        daemon_loop(pipeline, args.voice, args.speed)

    else:
        # ===== NORMAL MODE =====
        # One-shot synthesis from stdin or interactive input

        # Get text input
        text = get_input_text()
        print(f"Synthesizing: {text}")

        # Check CUDA
        device = "cuda" if torch.cuda.is_available() else "cpu"
        print(f"Using device: {device}")

        # Load model
        print("Loading Kokoro model...")
        pipeline = KPipeline(lang_code='a')
        print("Model loaded successfully!")

        # Display voice/speed info
        print(f"Using voice: {args.voice}")
        if args.speed != 1.0:
            print(f"Using speed: {args.speed}x")

        # Synthesize and play
        synthesize_and_play_streaming(pipeline, text, args.voice, args.speed)


