![License: MIT](https://img.shields.io/badge/License-MIT-00F0FF.svg)
# Jarvis-Assistant---Trail-phase-Beta-
A local-first, hands-free Windows AI assistant powered by Ollama (Qwen3), Faster-Whisper, and FastMCP—built for 6GB VRAM GPUs with wake-word activation, modular system tools, and a floating desktop HUD
# J.A.R.V.I.S. Lite — Local-First Hands-Free Windows AI Assistant

**Jarvis Lite** is a modular, low-latency, hands-free AI desktop assistant engineered for Windows. Built around a **6GB VRAM GPU budget**, it combines offline wake-word detection, GPU-accelerated speech recognition, local LLM reasoning via **Ollama (`qwen3:4b`)**, neural voice synthesis, and a **FastMCP (Model Context Protocol)** tool server for safe local file and system automation.

---

## Table of Contents

1. [Key Features](#key-features)
2. [Hardware & Compute Specifications](#hardware--compute-specifications)
3. [Technology Stack & Model Architecture](#technology-stack--model-architecture)
4. [System Architecture & Voice State Machine](#system-architecture--voice-state-machine)
5. [Repository Structure](#repository-structure)
6. [Prerequisites & Installation](#prerequisites--installation)
7. [Usage & Voice Commands](#usage--voice-commands)
8. [Security & Privacy Design](#security--privacy-design)
9. [Project Roadmap](#project-roadmap)

---

## Key Features

- **Always-On Wake-Word Activation:** Listens continuously on CPU using `openwakeword` (`hey_jarvis`) without consuming GPU VRAM while idle.
- **Tuned for Indian English:** Calibrated wake-word scoring (`0.25` threshold with versioned model key resolution) and `medium.en` Whisper transcription for reliable recognition.
- **Local LLM Reasoning:** Runs `qwen3:4b` locally through Ollama's OpenAI-compatible API (`http://localhost:11434/v1`) with asynchronous tool calling.
- **Modular MCP Tooling (`FastMCP`):** Exposes sandboxed local system tools over `stdio` transport for resolving Windows Shell folders and creating path-sanitized notes.
- **Voice-Sanitized Responses:** Automatically strips markdown, bullet symbols, asterisks, and emojis before synthesis so `edge-tts` speaks naturally.
- **Resilient Async Engine:** Uses `asyncio.Lock` concurrency control and automatic conversation turn-rollback on inference or tool errors.
- **Dual Execution Modes:** Run hands-free via microphone (`voice_jarvis.py`) or test rapidly via a lightweight text CLI (`brain.py`).

---

## Hardware & Compute Specifications

Jarvis Lite is specifically architected and quantized to run smoothly on mid-range consumer gaming/creator laptops without hitting Out-Of-Memory (OOM) errors:

| Component | Target / Development Specification | Role in Pipeline |
| :--- | :--- | :--- |
| **Operating System** | Windows 10 / Windows 11 (64-bit) | Native Win32 Shell API (`shell32`), PowerShell, `winget`, and WebView2 support |
| **GPU** | **NVIDIA GeForce RTX 3050 (6GB VRAM)** | Runs `qwen3:4b` (Ollama) + `faster-whisper` (`medium.en` `int8`) concurrently |
| **CPU** | Multi-core x86_64 Processor | Runs `openwakeword` ONNX inference, audio capture, `FastMCP` server, and UI |
| **Audio Input** | 16 kHz Mono Microphone | Streams 1280-sample `int16` PCM frames via `sounddevice` |
| **Audio Output** | System Speakers / Headphones | Plays synthesized neural speech via `pygame.mixer` |

### How the 6GB VRAM Budget Is Managed
1. **Idle State (`SLEEPING`):** Wake-word detection (`openwakeword`) runs strictly on the **CPU**, leaving GPU memory free.
2. **Quantized STT (`int8`):** `faster-whisper` (`medium.en`) uses CTranslate2 `int8` quantization to minimize VRAM footprint while maintaining high transcription accuracy.
3. **Compact 4B Reasoning Model:** `qwen3:4b` provides strong tool-calling and instruction-following capabilities while leaving headroom alongside Whisper inside 6GB VRAM.
4. **Zero-Electron UI Plan:** The upcoming floating HUD uses `pywebview` (Windows native Edge WebView2) rather than Electron to avoid bundling a memory-heavy Chromium process.

---

## Technology Stack & Model Architecture

| Layer | Technology / Library | Model / Configuration | Why It Was Chosen |
| :--- | :--- | :--- | :--- |
| **LLM Runtime** | **Ollama** + `openai` (`AsyncOpenAI`) | `qwen3:4b` (`http://localhost:11434/v1`) | 100% local inference with native tool/function calling and async non-blocking requests |
| **Speech-to-Text (STT)** | **Faster-Whisper** (`faster-whisper`) | `medium.en` (`int8` CUDA/CPU) | Up to 4x faster than standard OpenAI Whisper via CTranslate2 with low VRAM usage |
| **Wake-Word Engine** | **OpenWakeWord** (`openwakeword`) | `hey_jarvis` (ONNX on CPU) | Lightweight, offline wake-word spotting with low idle CPU overhead |
| **Text-to-Speech (TTS)** | **Edge-TTS** + **Pygame** | `en-GB-RyanNeural` + `pygame.mixer` | Crisp British-English neural voice cadence with reliable local audio playback |
| **Agent Tool Protocol** | **FastMCP** (`mcp`) | `stdio` transport (`AsyncExitStack`) | Clean separation between the LLM brain and local OS actions; easy to add new tools |
| **Audio I/O** | **SoundDevice** (`sounddevice`) + NumPy | 16,000 Hz, 1-channel (`mono`), `int16` | Low-latency raw PCM audio streaming in 1280-sample frames |
| **OS Integration** | Python `ctypes` (`shell32.dll`) | `SHGetFolderPathW` (`CSIDL` constants) | Accurately resolves Windows user directories even when moved (e.g., OneDrive) |

---

## System Architecture & Voice State Machine

```text
+-----------------------------------------------------------------------------+
|                          VOICE PIPELINE (voice_jarvis.py)                   |
|                                                                             |
|  [Mic: 16kHz Mono int16]                                                    |
|         │                                                                   |
|         ▼  (1280-sample frames)                                             |
|  ┌─────────────────────┐   score > 0.25    ┌─────────────────────────────┐  |
|  │   SLEEPING STATE    │ ────────────────► │        ACTIVE STATE         │  |
|  │ openwakeword (CPU)  │                   │ Speaks "Online."            │  |
|  │ ("hey_jarvis" ONNX) │ ◄──────────────── │ faster-whisper (medium.en)  │  |
|  └─────────────────────┘  20s inactivity / └──────────────┬──────────────┘  |
|                           "standby"                       │                 |
+-----------------------------------------------------------┼─────────────────+
                                                            │ Transcribed Text
                                                            ▼
+-----------------------------------------------------------------------------+
|                          CORE ENGINE (jarvis_engine.py)                     |
|                                                                             |
|  • Acquires asyncio.Lock & appends user turn (with rollback on error)       |
|  • Sends prompt + tool schemas to Ollama (qwen3:4b) via AsyncOpenAI         |
|  • Strips markdown, bullets, asterisks & emojis for clean TTS output        |
+--------------------------------------┬──────────────────────────────────────+
                                       │ stdio (JSON-RPC / AsyncExitStack)
                                       ▼
+-----------------------------------------------------------------------------+
|                        MCP TOOL SERVER (tools_server.py)                    |
|                                                                             |
|  • resolve_target_folder(location)  ──► Windows Shell API (SHGetFolderPathW)|
|  • create_note(filename, content)   ──► Path-sanitized file creation        |
|  • list_workspace_files()           ──► Workspace directory inspection      |
+-----------------------------------------------------------------------------+
