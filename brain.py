import asyncio

from jarvis_engine import JarvisEngine


async def run_jarvis() -> None:
    print("Booting Jarvis-Hands MCP Server...")

    async with JarvisEngine() as engine:
        print(f"Connected! Loaded tools: {engine.tool_names}")
        print("Jarvis Lite text CLI is online. Type 'exit' to quit.\n")

        while True:
            try:
                user_input = (await asyncio.to_thread(input, "You: ")).strip()
            except (EOFError, KeyboardInterrupt):
                print("\nShutting down Jarvis Lite.")
                break

            if not user_input:
                continue
            if user_input.lower() in ["exit", "quit"]:
                print("Shutting down Jarvis Lite.")
                break

            try:
                result = await engine.chat(user_input)
            except Exception as exc:
                print(f"\n[Error] {exc}\n")
                continue

            for call in result["tool_calls"]:
                print(f"  [MCP Action -> Calling '{call['name']}' with {call['arguments']}]")
                print(f"  [MCP Result -> {call['result']}]")

            print(f"\nJarvis: {result['reply']}\n")


if __name__ == "__main__":
    asyncio.run(run_jarvis())
