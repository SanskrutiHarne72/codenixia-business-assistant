"""Lightweight knowledge-base retrieval for grounding chatbot responses."""

from dataclasses import dataclass
import json
from pathlib import Path
import re


STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "for", "from",
    "how", "i", "in", "is", "it", "me", "my", "of", "on", "or", "our", "please",
    "tell", "that", "the", "this", "to", "us", "we", "what", "when", "where",
    "which", "who", "with", "you", "your",
}


@dataclass(frozen=True)
class KnowledgeEntry:
    """Single business or course knowledge article."""

    id: str
    category: str
    title: str
    keywords: tuple[str, ...]
    content: str


class KnowledgeBase:
    """Loads structured business/course facts and retrieves relevant context."""

    def __init__(self, json_path: Path) -> None:
        self.json_path = json_path
        self.entries = self._load_entries()

    def _load_entries(self) -> list[KnowledgeEntry]:
        if not self.json_path.exists():
            return []
        raw = json.loads(self.json_path.read_text(encoding="utf-8"))
        return [
            KnowledgeEntry(
                id=item["id"],
                category=item["category"],
                title=item["title"],
                keywords=tuple(k.lower().strip() for k in item.get("keywords", [])),
                content=item["content"],
            )
            for item in raw
        ]

    @staticmethod
    def tokenize(text: str) -> set[str]:
        tokens = set(re.findall(r"[a-z0-9]+", text.lower()))
        normalized: set[str] = set()
        for token in tokens:
            if token in STOPWORDS or len(token) <= 1:
                continue
            normalized.add(token)
            if len(token) > 4 and token.endswith("s"):
                normalized.add(token[:-1])
        return normalized

    def search(self, query: str, top_k: int = 3) -> list[KnowledgeEntry]:
        """Rank entries by keyword/phrase match and content token overlap."""
        query_tokens = self.tokenize(query)
        normalized_query = " ".join(re.findall(r"[a-z0-9]+", query.lower()))
        if not query_tokens and not normalized_query:
            return []

        scored: list[tuple[float, KnowledgeEntry]] = []
        for entry in self.entries:
            keyword_hits = 0
            for kw in entry.keywords:
                if " " in kw:
                    if kw in normalized_query:
                        keyword_hits += 1
                elif kw in query_tokens or (len(kw) > 4 and kw.endswith("s") and kw[:-1] in query_tokens):
                    keyword_hits += 1

            title_tokens = self.tokenize(entry.title)
            content_tokens = self.tokenize(entry.content)
            title_hits = len(query_tokens & title_tokens)
            content_hits = len(query_tokens & content_tokens)
            score = (keyword_hits * 3.0) + (title_hits * 2.0) + (content_hits * 1.0)
            if score > 0:
                scored.append((score, entry))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [entry for _, entry in scored[:top_k]]
