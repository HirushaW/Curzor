"""Word suggestions for Keyboard mode (Phase D): prefix completion, nothing saved.

Words typed in this session rank first, most recent first; they live in memory only, so Curzor
never records what the user typed (PROJECT_PLAN.md principle 5).
"""

from __future__ import annotations

from typing import Iterable

MAX_SESSION_WORDS = 200
MIN_LEARN = 2


class Suggester:
    def __init__(self, words: Iterable[str]) -> None:
        self.words: tuple[str, ...] = tuple(dict.fromkeys(w.lower() for w in words if w))
        self.session: list[str] = []  # most recent last

    def learn(self, word: str) -> None:
        w = word.lower()
        if len(w) < MIN_LEARN or not w.isalpha():
            return
        if w in self.session:
            self.session.remove(w)
        self.session.append(w)
        del self.session[:-MAX_SESSION_WORDS]

    def suggest(self, prefix: str, n: int = 3) -> list[str]:
        p = prefix.lower()
        if not p:
            return []
        out: list[str] = []
        for w in list(reversed(self.session)) + list(self.words):
            if w != p and w.startswith(p) and w not in out:
                out.append(w)
                if len(out) == n:
                    break
        return out
