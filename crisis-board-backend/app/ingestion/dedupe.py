import hashlib
import re


def normalize_title(title: str) -> str:
    if not title:
        return ""
    t = title.lower().strip()
    t = re.sub(r"[^a-z0-9 ]", "", t)
    t = re.sub(r"\s+", " ", t)
    return t


def dedupe_hash(source: str, title: str) -> str:
    """Same story reported by two connectors, or re-fetched on the next
    5-minute cycle, hashes to the same value so the pipeline can skip it."""
    normalized = normalize_title(title)
    return hashlib.sha256(f"{source}:{normalized}".encode()).hexdigest()
