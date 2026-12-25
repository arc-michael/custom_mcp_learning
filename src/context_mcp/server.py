from mcp.server.mcpserver import MCPServer
from context_mcp.tools.read_context import read_context_tools
from context_mcp.tools.write_context import write_context_tools

mcp = MCPServer("albert")

read_context_tools(mcp)
write_context_tools(mcp)
@mcp.tool()
def add(a: int, b: int) -> int:
    """Add two numbers."""
    return a + b


@mcp.resource("greeting://{name}")
def greeting(name: str) -> str:
    """Greet someone by name."""
    return f"Hello, {name}!"


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
