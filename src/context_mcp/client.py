import asyncio
import json
import os
from pathlib import Path

from openai import AsyncOpenAI
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from context_mcp.utils.manager import AutoMemoryManager

# Ollama exposes an OpenAI-compatible API; point the client at it.
# Override with env vars if your Ollama runs elsewhere (e.g. another machine / tunnel).
OLLAMA_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434/v1")
MODEL_NAME = os.environ.get("OLLAMA_MODEL", "qwen2.5:1.5b")

llm_client = AsyncOpenAI(
    base_url=OLLAMA_BASE_URL,
    api_key="ollama",  # required by the OpenAI SDK, ignored by Ollama
)

# client.py lives at <project-root>/src/context_mcp/client.py, so parents[2] is the root.
PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Launch the MCP server through its console script (see [project.scripts] in pyproject.toml).
SERVER_ARGS = ["run", "--project", str(PROJECT_ROOT), "context-mcp"]

DOT_FRAMES = ["   ", ".  ", ".. ", "..."]


async def show_dots(label: str, coro):
    """Run `coro` while animating a moving-dots loading bar on one terminal line."""
    task = asyncio.ensure_future(coro)
    frame = 0
    while not task.done():
        print(f"\r{label}{DOT_FRAMES[frame % len(DOT_FRAMES)]}", end="", flush=True)
        frame += 1
        await asyncio.sleep(0.2)
    # Clear the loading line before printing the real result.
    print("\r" + " " * (len(label) + 4) + "\r", end="", flush=True)
    return task.result()


async def run_chat():
    memory = AutoMemoryManager(max_short_term=5)
    server_params = StdioServerParameters(
        command="uv",
        args=SERVER_ARGS,
    )

    print("connecting to MCP Server...", flush=True)
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            system_prompt = (
                "You are Albert, a coding assistant. Use read_context and write_context "
                "to inspect and edit project files safely."
            )

            # Fetch the list of tools (read_context & write_context) from the server.
            mcp_tools = await session.list_tools()
            openai_tools = [
                {
                    "type": "function",
                    "function": {
                        "name": tool_call.name,
                        "description": tool_call.description or "",
                        "parameters": tool_call.input_schema,
                    },
                }
                for tool_call in mcp_tools.tools
            ]

            print("mcp is ready! Type 'exit' to quit.\n")
            while True:
                user_input = input("You: ").strip()
                if user_input.lower() in {"exit", "quit"}:
                    break

                # 1. AUTOMATICALLY load long-term + short-term memory
                messages = memory.build_messages_for_llm(system_prompt, user_input)

                # 2. Loop model & tool calls until the model stops calling tools
                reply = ""
                while True:
                    try:
                        response = await show_dots(
                            "Thinking",
                            llm_client.chat.completions.create(
                                model=MODEL_NAME,
                                messages=messages,
                                tools=openai_tools,
                            ),
                        )
                    except Exception as e:
                        print(f"\nError: failed to call the model ({e}). "
                              "check your ai token\n")
                        break
                    msg = response.choices[0].message

                    # If the model is done using tools, exit the loop and get the final answer
                    if not msg.tool_calls:
                        reply = msg.content or ""
                        break

                    # If the model is still calling tools, execute all of them and repeat
                    messages.append(msg)
                    for tool_call in msg.tool_calls:
                        fn_name = tool_call.function.name
                        try:
                            fn_args = json.loads(tool_call.function.arguments or "{}")
                            if not isinstance(fn_args, dict):
                                fn_args = {}
                        except json.JSONDecodeError:
                            print(f"[Tool '{fn_name}' sent invalid JSON arguments; skipped]")
                            continue
                        print(f"[Running tool: {fn_name} -> {fn_args}]")

                        result = await show_dots(
                            "running the tool...",
                            session.call_tool(fn_name, fn_args),
                        )
                        tool_output = ""
                        for item in result.content or []:
                            text = getattr(item, "text", None)
                            if text:
                                tool_output += text

                        messages.append({
                            "role": "tool",
                            "tool_call_id": tool_call.id,
                            "content": tool_output,
                        })

                print(f"\nMCP: {reply}\n")

                # 3. AUTOMATICALLY save the conversation to memory without prompting the AI
                memory.save_turn(user_input, reply)


def main() -> None:
    try:
        asyncio.run(run_chat())
    except KeyboardInterrupt:
        print("\nSampai jumpa!")


if __name__ == "__main__":
    main()
