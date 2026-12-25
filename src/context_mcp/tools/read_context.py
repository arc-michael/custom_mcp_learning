import os 
from pathlib import Path
from context_mcp.blocked_rules import (
    BASE_DIR,
    BLOCKED_FILES,
    BLOCKED_EXTENSIONS,
    BLOCKED_DIRS,
)

BLOCKED_FILES = {".env", ".git", "id_rsa", "id_ed25519"}

def read_context_tools(mcp):
    @mcp.tool()
    def read_context(file_path: str) -> str:
        """ add text context for ai """
      ##  target = path(file_path).resolve()
        target = (BASE_DIR / file_path).resolve()


        ## accese scope
        
        if not target.is_relative_to(BASE_DIR):
            return f"accese denied '{file_path} '"


        if target.name in BLOCKED_FILES or any(part in BLOCKED_FILES for part in target.parts):
            return f"accses denied: file is protectecting"


        if not target.exists() or not target.is_file():
            return  f"error: file '{file_path}' not found"

        try: 
            return target.read_text(encoding= "utf-8")
        except Exception as e:
            return f"failed to read the file: {str(e)}"