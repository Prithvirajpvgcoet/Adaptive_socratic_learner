"""Lightweight web research for Roadmap Generation using ddgs, Wikipedia API, and trafilatura."""

from __future__ import annotations

import asyncio
from urllib.parse import quote

import httpx
import trafilatura
from ddgs import DDGS


async def _fetch_wikipedia_summary(topic: str) -> str:
    """Query Wikipedia search + summary API with short timeouts."""
    headers = {"User-Agent": "SocraticLearningPlatform/1.0 (student-project)"}
    try:
        async with httpx.AsyncClient(timeout=4.0, headers=headers) as client:
            search = await client.get(
                "https://en.wikipedia.org/w/api.php",
                params={
                    "action": "query",
                    "list": "search",
                    "srsearch": topic,
                    "format": "json",
                    "srlimit": 2,
                },
            )
            search.raise_for_status()
            hits = search.json().get("query", {}).get("search", [])
            if not hits:
                return ""
            title = hits[0]["title"]
            summary = await client.get(
                f"https://en.wikipedia.org/api/rest_v1/page/summary/{quote(title)}"
            )
            if summary.status_code == 200:
                data = summary.json()
                return f"Wikipedia ({title}): {data.get('extract', '')}"
    except Exception:
        return ""
    return ""


def _ddgs_and_trafilatura_sync(topic: str) -> str:
    """Run synchronous DuckDuckGo search + trafilatura text extraction."""
    snippets: list[str] = []
    urls: list[str] = []
    try:
        results = DDGS().text(f"{topic} syllabus curriculum prerequisites", max_results=4)
        for item in results or []:
            title = item.get("title", "")
            body = item.get("body", "")
            href = item.get("href", "")
            if title or body:
                snippets.append(f"- {title}: {body}")
            if href and len(urls) < 2:
                urls.append(href)
    except Exception:
        pass

    for url in urls:
        try:
            downloaded = trafilatura.fetch_url(url)
            if downloaded:
                extracted = trafilatura.extract(downloaded, include_comments=False)
                if extracted:
                    snippets.append(extracted[:1000])
        except Exception:
            continue

    return "\n".join(snippets)


async def research_topic(topic: str) -> str:
    """Gather concise web + Wikipedia background context for a subject."""
    wiki_task = asyncio.create_task(_fetch_wikipedia_summary(topic))
    web_task = asyncio.to_thread(_ddgs_and_trafilatura_sync, topic)
    wiki_text, web_text = await asyncio.gather(wiki_task, web_task)
    combined = "\n\n".join(part for part in (wiki_text, web_text) if part.strip())
    return combined[:4500]
