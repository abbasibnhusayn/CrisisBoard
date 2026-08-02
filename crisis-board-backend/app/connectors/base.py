"""
Every connector fetches from ONE real public source and returns a list of
plain dicts in a common shape. No connector fabricates data — if the
upstream call fails, it returns an empty list and logs the failure so the
pipeline can report a degraded source count instead of pretending nothing
happened.
"""
from abc import ABC, abstractmethod
from typing import List, Dict


class BaseConnector(ABC):
    name: str = "base"

    @abstractmethod
    async def fetch(self) -> List[Dict]:
        """Return a list of dicts with at minimum:
        {title, body, source_url, published_at, source, category, country, lat, lon}
        Fields the source doesn't provide should be left None — the AI
        analysis stage fills in what it can, it never invents source facts.
        """
        raise NotImplementedError
