# Jarvis Lite — Project Rules & Architecture

## 1. Project Overview
Jarvis Lite is a local-first personal AI assistant that uses Ollama for LLM inference and the Model Context Protocol (MCP) for safe tool execution, exposed via a FastAPI backend and a React frontend.

## 2. Hardware & Inference Constraints
- **GPU:** NVIDIA RTX 3050 (6GB VRAM) for Whisper STT; RTX 2050 (4GB VRAM) for Ollama `qwen3:4b` inference.
- **Local Model:** `qwen3:4b` via Ollama (`http://localhost:11434/v1`).
- Keep system prompts and tool schemas concise to avoid VRAM overflow into system RAM.
- Keep `/no_think` in default conversational system prompts so `qwen3:4b` stays fast.
- Whisper STT: `medium.en` on CUDA int8 preferred; CPU int8 fallback available.

## 3. Core Architecture (Do Not Break)
- `tools_server.py`: FastMCP server running over `stdio` transport (`mcp.run(transport="stdio")`). Do NOT convert this into HTTP endpoints.
- `jarvis_engine.py` / `brain.py`: MCP Host/Client connecting Ollama (`openai` SDK pointed at `localhost:11434/v1`) to `tools_server.py` using `sys.executable`.
- `api.py`: FastAPI wrapper exposing `/chat`, `/health`, and `/reset` endpoints for the React UI.
- `frontend/`: React (Vite) web interface communicating with FastAPI over HTTP.

## 4. Security & Coding Standards
- **File Safety:** Any new file-writing or file-reading tool in `tools_server.py` must sanitize paths (`os.path.basename` or strict workspace root checks) to prevent directory traversal outside `jarvis-lite`.
- **Environment:** Virtual environment is `.myenv` (Windows). Never modify or commit `.myenv/`.
- **Error Handling:** MCP tools must catch exceptions and return readable error strings rather than crashing the `stdio` subprocess.

## 5. Collaboration & Mentorship Rules for OpenCode
- **Plan First:** Always outline architectural changes and list affected files before modifying code.
- **Incremental Changes:** Edit one logical module at a time; never rewrite the entire project in one pass.
- **Explain the Why:** Briefly explain the backend/frontend interaction and trade-offs for every major change.-