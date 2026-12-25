import json
import sqlite3
from pathlib import Path
from context_mcp.blocked_rules import BASE_DIR

class AutoMemoryManager:
    def __init__(self, max_short_term: int = 8):
        self.memory_dir = BASE_DIR / "parent_memory"
        self.memory_dir.mkdir(parents=True, exist_ok=True)
        self.short_term_path = self.memory_dir / "short_term.json"
        self.db_path = self.memory_dir / "long_term.db"
        self.max_short_term = max_short_term
        self._init_db()

    def _init_db(self):
        if not self.short_term_path.exists():
            self.short_term_path.write_text("[]", encoding="utf-8")
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS summaries (id INTEGER PRIMARY KEY AUTOINCREMENT, content TEXT)"
            )

    def build_messages_for_llm(self, system_prompt: str, user_input: str) -> list[dict]:
        """Automatically called before sending a prompt to the local model."""
        with sqlite3.connect(self.db_path) as conn:
            rows = conn.execute("SELECT content FROM summaries ORDER BY id DESC LIMIT 3").fetchall()
        long_term_context = "\n".join(r[0] for r in reversed(rows))

        full_system = system_prompt
        if long_term_context:
            full_system += f"\n\n[Previous Conversation Summaries]:\n{long_term_context}"

        short_term = json.loads(self.short_term_path.read_text(encoding="utf-8"))
        return [{"role": "system", "content": full_system}] + short_term + [{"role": "user", "content": user_input}]

    def save_turn(self, user_input: str, assistant_reply: str, summarizer_fn=None):
        """Automatically called after the local model finishes replying."""
        history = json.loads(self.short_term_path.read_text(encoding="utf-8"))
        history.append({"role": "user", "content": user_input})
        history.append({"role": "assistant", "content": assistant_reply})

        # If short-term messages exceed the limit, compress the oldest messages into long-term storage
        if len(history) > self.max_short_term:
            to_compress = history[:-4]
            history = history[-4:]
            raw_text = "\n".join(f"{m['role']}: {m['content']}" for m in to_compress)
            summary = summarizer_fn(raw_text) if summarizer_fn else raw_text[:500]

            with sqlite3.connect(self.db_path) as conn:
                conn.execute("INSERT INTO summaries (content) VALUES (?)", (summary,))

        self.short_term_path.write_text(json.dumps(history, indent=2), encoding="utf-8")
