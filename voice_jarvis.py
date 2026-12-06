import asyncio
import os
import re
import sys
import tempfile
import threading
from collections import deque

import edge_tts
import numpy as np
import pygame
import sounddevice as sd
from faster_whisper import WhisperModel

# --- Wake-word activation (openwakeword) ---
try:
    import openwakeword
    import openwakeword.utils

    # Download 'hey_jarvis' model only if not already cached
    openwakeword.utils.download_models(["hey_jarvis"])
    oww_model = openwakeword.Model(wakeword_models=["hey_jarvis"], inference_framework="onnx")
    # Score threshold for wake word
    WAKE_THRESHOLD = 0.5
except Exception as e:
    print(f"[WARN] openwakeword could not be initialized: {e}")
    oww_model = None
    WAKE_THRESHOLD = 0.5

from jarvis_engine import JarvisEngine

# --- Audio capture settings ---
SAMPLE_RATE = 16000
CHANNELS = 1
CHUNK_SAMPLES = 1280  # 1280 samples @ 16kHz ≈ 80ms per wake-word chunk

SPEECH_THRESHOLD = 0.015      # RMS energy to trigger speech start
SILENCE_THRESHOLD = 0.012     # RMS energy considered silence
SILENCE_DURATION = 1.3        # seconds of silence before stopping recording
PRE_ROLL_DURATION = 0.3       # seconds of audio kept before speech onset
MIN_SPEECH_DURATION = 0.35    # ignore short clicks/pops
MAX_RECORD_SECONDS = 25.0     # safety cap per utterance

# --- State machine ---
SLEEPING, ACTIVE, SHUTTING_DOWN = "sleeping", "active", "shutting_down"

# --- Speech-to-Text & Text-to-Speech settings ---
TTS_VOICE = "en-GB-RyanNeural"
EXIT_PHRASES = {"exit", "quit", "goodbye jarvis", "stop listening"}

# --- Shutdown phrases (lowercase, punctuation-stripped) ---
SLEEP_PHRASES = {"standby", "stand by", "go to sleep"}
SHUTDOWN_PHRASES = {"shutdown jarvis", "shut down jarvis", "close jarvis", "exit jarvis"}


def clean_for_tts(text: str) -> str:
    """Remove stray markdown symbols as a safety net before TTS synthesis."""
    cleaned = re.sub(r"[*`#]+", "", text)
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.strip()


def record_until_silence(stop_event: threading.Event) -> np.ndarray | None:
    """Block until speech is detected and ends with trailing silence."""
    pre_roll_chunks = max(1, int(PRE_ROLL_DURATION / (CHUNK_SAMPLES / SAMPLE_RATE)))
    pre_roll: deque[np.ndarray] = deque(maxlen=pre_roll_chunks)
    recorded_chunks: list[np.ndarray] = []

    speaking = False
    silence_elapsed = 0.0
    speech_elapsed = 0.0

    chunk_duration = CHUNK_SAMPLES / SAMPLE_RATE

    with sd.InputStream(
        samplerate=SAMPLE_RATE,
        channels=CHANNELS,
        dtype="int16",
        blocksize=CHUNK_SAMPLES,
    ) as stream:
        while not stop_event.is_set():
            chunk, overflowed = stream.read(CHUNK_SAMPLES)
            if overflowed:
                continue

            # Wake-word model expects int16; keep a copy for later transcription
            mono = chunk[:, 0].copy()

            if not speaking:
                pre_roll.append(mono)
                rms = float(np.sqrt(np.mean(np.square(mono.astype(np.float32) / 32768.0**2))))
                if rms >= SPEECH_THRESHOLD:
                    speaking = True
                    recorded_chunks.extend(pre_roll)
                    pre_roll.clear()
                    speech_elapsed = len(recorded_chunks) * chunk_duration
                    silence_elapsed = 0.0
                    print("  [Listening...]")
            else:
                recorded_chunks.append(mono)
                speech_elapsed += chunk_duration

                if rms < SILENCE_THRESHOLD:
                    silence_elapsed += chunk_duration
                else:
                    silence_apsed = 0.0

                if silence_elapsed >= SILENCE_DURATION or speech_elapsed >= MAX_RECORD_SECONDS:
                    break

    if stop_event.is_set() or not recorded_chunks:
        return None

    # Trim trailing silence duration and reject ultra-short noises
    active_duration = speech_elapsed - silence_elapsed
    if active_duration < MIN_SPEECH_DURATION:
        return None

    return np.concatenate(recorded_chunks).astype(np.float32)


def transcribe_audio(whisper_model: WhisperModel, audio: np.ndarray) -> str:
    """Transcribe 16 kHz float32 audio with Indian English tuning."""
    segments, _ = whisper_model.transcribe(
        audio,
        beam_size=3,
        vad_filter=True,
        condition_on_previous_text=False,
        initial_prompt="Jarvis, list workspace files, create a note, check folder, test_run.txt, Python.",
    )
    text = " ".join(seg.text.strip() for seg in segments).strip()
    print(f"You said: {text}")
    return text


async def speak_text(text: str) -> None:
    """Synthesize speech with edge-tts and play it via pygame."""
    tts_text = clean_for_tts(text)
    if not tts_text:
        return

    fd, temp_path = tempfile.mkstemp(suffix=".mp3", prefix="jarvis_tts_")
    os.close(fd)

    try:
        communicate = edge_tts.Communicate(tts_text, voice=TTS_VOICE)
        await communicate.save(temp_path)

        pygame.mixer.music.load(temp_path)
        pygame.mixer.music.play()
        while pygame.mixer.music.get_busy():
            await asyncio.sleep(0.05)
    finally:
        try:
            pygame.mixer.music.unload()
        except Exception:
            pass
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except OSError:
                pass


async def run_voice_jarvis() -> None:
    # --- Load Whisper STT ---
    # Preferred: CUDA int8 on RTX 3050 (6GB VRAM) for better Indian English accuracy.
    # Fall back to CPU int8 if CUDA DLLs are missing or device unavailable.
    try:
        import torch
        _HAS_CUDA = torch.cuda.is_available()
    except Exception:
        _HAS_CUDA = False

    print(
        f"Loading Whisper 'medium.en' "
        f"{'(CUDA)' if _HAS_CUDA else '(CPU fallback)'} (int8)..."
    )
    try:
        whisper_model = await asyncio.to_thread(
            WhisperModel,
            "medium.en",
            device="cuda" if _HAS_CUDA else "cpu",
            compute_type="int8",
        )
    except Exception:
        whisper_model = await asyncio.to_thread(
            WhisperModel,
            "medium.en",
            device="cpu",
            compute_type="int8",
        )

    pygame.mixer.init()
    stop_event = threading.Event()

    # --- Wake-word model ready? ---
    if oww_model is None:
        print("[WARN] Wake-word model not available; listening for speech only.")
        # Fall back to speech-only mode (no wake-word)
        sleeping = True
    else:
        sleeping = True

    print("Booting Jarvis-Hands MCP Server...")
    try:
        async with JarvisEngine() as engine:
            print(f"Connected! Loaded tools: {engine.tool_names}")
            state = SLEEPING if sleeping else ACTIVE
            print(
                f"Voice Jarvis is ready. Say 'Hey Jarvis' to wake up (or speak directly).\n"
            )

            # --- Inactivity timer in ACTIVE state ---
            active_since = None

            while True:
                # ---- 1. Wake-word detection (continuous, low-latency) ----
                if oww_model is not None and state == SLEEPING:
                    # Read one chunk for wake-word prediction
                    try:
                        with sd.InputStream(
                            samplerate=16000,
                            channels=1,
                            dtype="int16",
                            blocksize=1280,
                        ) as ww_stream:
                            indata, _ = ww_stream.read(1280)
                            # Flatten 2D (1280, 1) array to 1D (1280,) for ONNX Runtime
                            audio_chunk = indata.flatten().astype(np.int16)
                            # oww_model.predict returns dict of scores per wakeword
                            scores = oww_model.predict(audio_chunk)
                        hey_jarvis_score = scores.get("hey_jarvis", 0)
                        if hey_jarvis_score > WAKE_THRESHOLD:
                            # Reset residual buffer so we don't double-trigger
                            oww_model.reset()
                            state = ACTIVE
                            active_since = asyncio.get_event_loop().time()
                            await speak_text("Online.")
                            print("\n[Wake-word detected!] Say your command.\n")
                    except Exception as e:
                        print(f"[WARN] Wake-word listen error: {e}")

                # ---- 2. If ACTIVE: listen, intercept controls, chat ----
                if state == ACTIVE:
                    # Record user utterance (silence-detection based)
                    audio = await asyncio.to_thread(record_until_silence, stop_event)
                    if audio is None:
                        if stop_event.is_set():
                            break
                        # No speech detected; check inactivity timeout
                        now = asyncio.get_event_loop().time()
                        if active_since is not None and (now - active_since) >= 20.0:
                            await speak_text("Standing by.")
                            state = SLEEPING
                            active_since = None
                            print("\n[Timeout] Returning to sleeping state.\n")
                        continue

                    # Reset inactivity timer since we heard speech
                    active_since = asyncio.get_event_loop().time()

                    # Transcribe
                    transcript = await asyncio.to_thread(transcribe_audio, whisper_model, audio)

                    # --- Intercept control phrases BEFORE engine.chat() ---
                    normalized = re.sub(r"[^\w\s]", "", transcript).strip().lower()

                    if normalized in SLEEP_PHRASES:
                        await speak_text("Standing by.")
                        state = SLEEPING
                        active_since = None
                        print("\n[Sleep phrase] Returning to sleeping state.\n")
                        continue

                    if normalized in SHUTDOWN_PHRASES:
                        await speak_text("Shutting down.")
                        state = SHUTTING_DOWN
                        # Break will exit the `async with` block, closing JarvisEngine
                        break

                    # Normal chat flow
                    print(f"Jarvis thinking...")
                    try:
                        result = await engine.chat(transcript)
                    except Exception as exc:
                        print(f"[Error] {exc}")
                        await speak_text("Sorry, I ran into an error processing that request.")
                        continue

                    for call in result["tool_calls"]:
                        print(f"  [MCP Action -> Calling '{call['name']}' with {call['arguments']}]")
                        print(f"  [MCP Result -> {call['result']}]")

                    reply = result["reply"]
                    print(f"Jarvis: {reply}\n")
                    await speak_text(reply)

                    # Brief pause so speaker audio does not immediately re-trigger
                    await asyncio.sleep(0.2)

                elif state == SHUTTING_DOWN:
                    # Clean exit from the `async with JarvisEngine()` context
                    break

                # Brief yield so the event loop can process other things
                await asyncio.sleep(0.01)

    except (KeyboardInterrupt, asyncio.CancelledError):
        stop_event.set()
        print("\nShutting down Voice Jarvis.")
    finally:
        stop_event.set()
        if pygame.mixer.get_init():
            pygame.mixer.quit()


if __name__ == "__main__":
    try:
        asyncio.run(run_voice_jarvis())
    except KeyboardInterrupt:
        print("\nShutting down Voice Jarvis.")
