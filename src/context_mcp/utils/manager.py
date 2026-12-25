import json
from pathlib import Path
from typing import Dict, List

MEMORY_FILE = Path(__file__).resolve().parents[2] / "memory.json"


class AutoMemoryManager:
    def __init__(self, max_short_term: int = 5):
        self.max_short_term = max_short_term
        self.short_term: List[Dict[str, str]] = []
        self.long_term: List[Dict[str, str]] = []
        self._load()

    def _load(self) -> None:
        if not MEMORY_FILE.exists():
            return
        try:
            data = json.loads(MEMORY_FILE.read_text(encoding="utf-8"))
            self.short_term = data.get("short_term", [])
            self.long_term = data.get("long_term", [])
        except (json.JSONDecodeError, OSError):
            self.short_term = []
            self.long_term = []

    def _save(self) -> None:
        try:
            MEMORY_FILE.write_text(
                json.dumps(
                    {"short_term": self.short_term, "long_term": self.long_term},
                    indent=2,
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
        except OSError:
            pass

    def build_messages_for_llm(self, system_prompt: str, user_input: str) -> List[Dict[str, str]]:
        messages: List[Dict[str, str]] = [{"role": "system", "content": system_prompt}]
        for turn in self.short_term:
            messages.append({"role": "user", "content": turn["user"]})
            messages.append({"role": "assistant", "content": turn["assistant"]})
        messages.append({"role": "user", "content": user_input})
        return messages

    def save_turn(self, user_input: str, reply: str) -> None:
        self.short_term.append({"user": user_input, "assistant": reply})
        if len(self.short_term) > self.max_short_term:
            overflow = self.short_term[: len(self.short_term) - self.max_short_term]
            self.long_term.extend(overflow)
            self.short_term = self.short_term[-self.max_short_term:]
        self._save()
