"""Tavily web search."""
from __future__ import annotations

import logging
import os
from typing import List

from langsmith import traceable

logger = logging.getLogger(__name__)


@traceable(run_type="retriever", name="tavily_search")
def _call_tavily(query: str, max_results: int) -> List[dict]:
    """Raises on failure, so the error shows up in LangSmith."""
    from langchain_community.tools.tavily_search import TavilySearchResults  # type: ignore

    results = TavilySearchResults(max_results=max_results).invoke({"query": query})
    if isinstance(results, str):  # the tool reports errors as a string
        raise RuntimeError(results)

    return [
        {
            "title": r.get("title") or "",
            "url": r.get("url") or "",
            "snippet": r.get("content") or r.get("snippet") or "",
            "published_at": r.get("published_date") or r.get("published_at"),
            "source": r.get("source"),
        }
        for r in results or []
    ]


def _tavily_search(query: str, max_results: int = 5) -> List[dict]:
    if not os.getenv("TAVILY_API_KEY"):
        logger.warning("TAVILY_API_KEY not set, skipping search: %s", query)
        return []
    try:
        return _call_tavily(query, max_results)
    except Exception:
        logger.exception("Tavily search failed: %s", query)
        return []