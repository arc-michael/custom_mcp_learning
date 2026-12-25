import asyncio
import json
from pathlib import Path

from openai import AsyncOpenAI
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from context_mcp.utils.manager import AutoMemoryManager

# Point to your local model server endpoint (e.g., llama-cpp-python / Colab tunnel)
llm_client = AsyncOpenAI(
    base_url="http://localhost:8000/v1",  # Replace with your Colab ngrok URL or localhost
    api_key="not-needed",
)
MODEL_NAME = "qwen"  # Match the model name loaded on your LLM server

# Adjust the depth of .parents[...] based on the position of client.py relative to server.py
SERVER_PATH = Path(__file__).resolve().parents[3] / "server.py"


async def run_chat():
    memory = AutoMemoryManager(max_short_term=5)
    server_params = StdioServerParameters(
        command="uv",
        args=["run", str(SERVER_PATH)],
    )

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            system_prompt = (
                "You are Albert, a coding assistant. Use read_context and write_context "
                "to inspect and edit project files safely."
            )

            # Fetch the list of tools (read_context & write_context) from server.py
            mcp_tools = await session.list_tools()
            openai_tools = [
                {
                    "type": "function",
                    "function": {
                        "name": tool_call.name,
                        "description": tool_call.description,
                        "parameters": tool_call.inputSchema,
                    },
                }
                for tool_call in mcp_tools.tools
            ]

            print("Albert is ready! Type 'exit' to quit.\n")
            while True:
                user_input = input("You: ").strip()
                if user_input.lower() in {"exit", "quit"}:
                    break

                # 1. AUTOMATICALLY load long-term + short-term memory
                messages = memory.build_messages_for_llm(system_prompt, user_input)

                # 2. Loop model & tool calls until the model stops calling tools
                while True:
                    response = await llm_client.chat.completions.create(
                        model=MODEL_NAME,
                        messages=messages,
                        tools=openai_tools,
                    )
                    msg = response.choices[0].message

                    # If the model is done using tools, exit the loop and get the final answer
                    if not msg.tool_calls:
                        reply = msg.content or ""
                        break

                    # If the model is still calling tools, execute all of them and repeat the loop
                    messages.append(msg)
                    for tool_call in msg.tool_calls:
                        fn_name = tool_call.function.name
                        fn_args = json.loads(tool_call.function.arguments)
                        print(f"[Running tool: {fn_name} -> {fn_args}]")

                        result = await session.call_tool(fn_name, fn_args)
                        tool_output = result.content[0].text if result.content else ""

                        messages.append({
                            "role": "tool",
                            "tool_call_id": tool_call.id,
                            "content": tool_output,
                        })

                print(f"\nAlbert: {reply}\n")

                # 3. AUTOMATICALLY save the conversation to memory without prompting the AI
                memory.save_turn(user_input, reply)


if __name__ == "__main__":
    asyncio.run(run_chat())
