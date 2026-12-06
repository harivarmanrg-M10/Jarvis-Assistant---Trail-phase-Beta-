import asyncio
import json
import sys
from contextlib import AsyncExitStack
from pathlib import Path
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from openai import AsyncOpenAI

DEFAULT_MODEL = "qwen3:4b"
DEFAULT_BASE_URL = "http://localhost:11434/v1"
DEFAULT_API_KEY = "ollama"

VOICE_SYSTEM_PROMPT = (
    "You are Jarvis Lite, a fast, helpful local voice assistant. "
    "Use your available tools whenever the user asks to inspect workspace files or create notes. "
    "Respond in concise, natural spoken English suitable for text-to-speech. "
    "Never use markdown formatting, bullet points, numbered lists, asterisks, hashtags, emojis, or code blocks. "
    "Keep answers brief and direct. /no_think"
)


class JarvisEngine:
    """Reusable async host/client bridging Ollama and the stdio MCP tools server."""

    def __init__(
        self,
        model: str = DEFAULT_MODEL,
        base_url: str = DEFAULT_BASE_URL,
        api_key: str = DEFAULT_API_KEY,
        server_script: str | Path | None = None,
        system_prompt: str = VOICE_SYSTEM_PROMPT,
    ) -> None:
        self.model = model
        self.llm = AsyncOpenAI(base_url=base_url, api_key=api_key)
        self.server_script = (
            Path(server_script)
            if server_script is not None
            else Path(__file__).resolve().parent / "tools_server.py"
        )
        self.system_prompt = system_prompt

        self._exit_stack: AsyncExitStack | None = None
        self.session: ClientSession | None = None
        self.ollama_tools: list[dict[str, Any]] = []
        self.tool_names: list[str] = []
        self.messages: list[dict[str, Any]] = self._initial_messages()
        self._lock = asyncio.Lock()

    def _initial_messages(self) -> list[dict[str, Any]]:
        return [{"role": "system", "content": self.system_prompt}]

    @property
    def is_connected(self) -> bool:
        return self.session is not None

    async def start(self) -> None:
        """Start the stdio MCP server and keep the session open via AsyncExitStack."""
        if self.session is not None:
            return

        server_params = StdioServerParameters(
            command=sys.executable,
            args=[str(self.server_script)],
        )

        stack = AsyncExitStack()
        try:
            read_stream, write_stream = await stack.enter_async_context(
                stdio_client(server_params)
            )
            session = await stack.enter_async_context(
                ClientSession(read_stream, write_stream)
            )
            await session.initialize()

            mcp_tools = await session.list_tools()
            self.ollama_tools = [
                {
                    "type": "function",
                    "function": {
                        "name": tool.name,
                        "description": tool.description,
                        "parameters": tool.input_schema,
                    },
                }
                for tool in mcp_tools.tools
            ]
            self.tool_names = [tool.name for tool in mcp_tools.tools]
            self.session = session
            self._exit_stack = stack
        except Exception:
            await stack.aclose()
            self.session = None
            self._exit_stack = None
            raise

    async def close(self) -> None:
        """Cleanly shut down the MCP session and stdio subprocess."""
        if self._exit_stack is not None:
            try:
                await self._exit_stack.aclose()
            finally:
                self._exit_stack = None
                self.session = None
                self.ollama_tools = []
                self.tool_names = []

    async def __aenter__(self) -> "JarvisEngine":
        await self.start()
        return self

    async def __aexit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        await self.close()

    async def reset(self) -> None:
        """Clear conversation history while keeping the system prompt."""
        async with self._lock:
            self.messages = self._initial_messages()

    async def chat(self, user_message: str) -> dict[str, Any]:
        """Send a user message through Ollama + MCP tools and return reply metadata."""
        cleaned = user_message.strip()
        if not cleaned:
            raise ValueError("User message cannot be empty.")
        if self.session is None:
            raise RuntimeError("JarvisEngine is not started. Call 'await engine.start()' first.")

        async with self._lock:
            rollback_index = len(self.messages)
            tool_calls_log: list[dict[str, Any]] = []

            try:
                self.messages.append({"role": "user", "content": cleaned})

                response = await self.llm.chat.completions.create(
                    model=self.model,
                    messages=self.messages,
                    tools=self.ollama_tools or None,
                )
                msg = response.choices[0].message

                if msg.tool_calls:
                    self.messages.append(
                        {
                            "role": "assistant",
                            "content": msg.content or "",
                            "tool_calls": [
                                {
                                    "id": tc.id,
                                    "type": "function",
                                    "function": {
                                        "name": tc.function.name,
                                        "arguments": tc.function.arguments,
                                    },
                                }
                                for tc in msg.tool_calls
                            ],
                        }
                    )

                    for tool_call in msg.tool_calls:
                        fn_name = tool_call.function.name
                        raw_args = tool_call.function.arguments

                        if isinstance(raw_args, dict):
                            fn_args = raw_args
                        else:
                            try:
                                fn_args = json.loads(raw_args) if raw_args else {}
                            except json.JSONDecodeError as exc:
                                fn_args = {}
                                tool_output = f"Error parsing tool arguments: {exc}"
                            else:
                                tool_output = None

                        if tool_output is None:
                            try:
                                result = await self.session.call_tool(fn_name, fn_args)
                                if result.content:
                                    tool_output = "\n".join(
                                        getattr(block, "text", str(block))
                                        for block in result.content
                                    )
                                else:
                                    tool_output = "Tool completed with no output."
                            except Exception as exc:
                                tool_output = f"Error executing tool '{fn_name}': {exc}"

                        tool_calls_log.append(
                            {
                                "name": fn_name,
                                "arguments": fn_args,
                                "result": tool_output,
                            }
                        )

                        self.messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": tool_call.id,
                                "content": tool_output,
                            }
                        )

                    final_response = await self.llm.chat.completions.create(
                        model=self.model,
                        messages=self.messages,
                    )
                    reply = (final_response.choices[0].message.content or "").strip()
                else:
                    reply = (msg.content or "").strip()

                self.messages.append({"role": "assistant", "content": reply})
                return {"reply": reply, "tool_calls": tool_calls_log}

            except Exception:
                del self.messages[rollback_index:]
                raise
