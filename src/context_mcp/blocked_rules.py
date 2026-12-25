from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent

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