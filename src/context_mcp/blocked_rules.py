import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent

# Extra writable/readable roots outside the project, e.g. ~/Documents.
# Set ALLOWED_ROOTS="/home/michael/Documents:/home/michael/Downloads" before starting the chat.
EXTRA_ROOTS = [
    Path(p).resolve()
    for p in os.environ.get("ALLOWED_ROOTS", "").split(":")
    if p.strip()
]
ALLOWED_ROOTS = [BASE_DIR, *EXTRA_ROOTS]


def resolve_target(file_path: str) -> Path:
    """Resolve absolute paths as-is; relative paths are anchored to the project root."""
    p = Path(file_path)
    return p.resolve() if p.is_absolute() else (BASE_DIR / p).resolve()


def is_allowed(target: Path) -> bool:
    return any(target.is_relative_to(root) for root in ALLOWED_ROOTS)


BLOCKED_FILES = {
    ".env", ".env.local", ".env.production", "id_rsa",
    "id_ed25519", "known_host", "authorized_keys", "server.py",
    "blocked_rules.py"
    
}

BLOCKED_EXTENSIONS = {".pem", ".key", ".ppk", ".pub"}
BLOCKED_DIRS = {
    ".git",
    ".ssh",
    ".venv",
    "__pycache__",
    "parent_memory",
}