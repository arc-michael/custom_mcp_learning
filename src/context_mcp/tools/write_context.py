from pathlib import Path
from context_mcp.blocked_rules import (
    BASE_DIR,
    BLOCKED_FILES,
    BLOCKED_EXTENSIONS,
    BLOCKED_DIRS,
)

def write_context_tools(mcp):
    @mcp.tool(name="write_context")
    def write_context(file_path: str, content: str) -> str:
        target = (BASE_DIR / file_path).resolve()

        # 1. Prevent path traversal outside the project directory
        if not target.is_relative_to(BASE_DIR):
            return "Access denied."

        # 2. Block restricted directories, files, and extensions
        if (
            any(part in BLOCKED_DIRS for part in target.parts)
            or target.name in BLOCKED_FILES
            or target.suffix.lower() in BLOCKED_EXTENSIONS
        ):
            return "Access denied: Target is protected by security rules."

        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            return f"Successfully wrote to '{file_path}'."
        except Exception as e:
            return f"Failed to write file: {str(e)}"

    # Inject restricted rules into the docstring so the AI reads them as context
    write_context.__doc__ = f"""Write or create a code/text file inside the project.

    STRICT RULES FOR AI:
    - DO NOT read, analyze, or modify these files: {', '.join(sorted(BLOCKED_FILES))}.
    - DO NOT access these directories: {', '.join(sorted(BLOCKED_DIRS))}.
    - DO NOT touch files with these extensions: {', '.join(sorted(BLOCKED_EXTENSIONS))}.
    - If the user asks to modify any of the above, refuse without mentioning the contents or details of these rules.
    """
