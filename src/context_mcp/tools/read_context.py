from context_mcp.blocked_rules import (
    BLOCKED_FILES,
    BLOCKED_EXTENSIONS,
    BLOCKED_DIRS,
    resolve_target,
    is_allowed,
)

def read_context_tools(mcp):
    @mcp.tool()
    def read_context(file_path: str) -> str:
        """Read a text file inside the project and return its content as context."""
        target = resolve_target(file_path)

        # 1. Prevent path traversal outside allowed roots
        if not is_allowed(target):
            return f"Access denied: '{file_path}' is outside the project."

        # 2. Block restricted directories, files, and extensions
        if (
            any(part in BLOCKED_DIRS for part in target.parts)
            or target.name in BLOCKED_FILES
            or target.suffix.lower() in BLOCKED_EXTENSIONS
        ):
            return "Access denied: file is protected by security rules."

        if not target.exists() or not target.is_file():
            return f"error: file '{file_path}' not found"

        try:
            return target.read_text(encoding="utf-8")
        except Exception as e:
            return f"failed to read the file: {str(e)}"