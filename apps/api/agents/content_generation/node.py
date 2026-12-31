"""Module 4 Content Curation Engine: allow-listed search, LLM scoring, caching, link check."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import quote_plus, urlparse

import httpx
from ddgs import DDGS
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from agents._base import load_prompt
from agents.content_generation.schema import ResourceScoreList
from core.llm_client import LLMClient, LLMClientError
from db.models import Concept, Resource

TRUSTED_DOMAINS: frozenset[str] = frozenset(
    {
        "en.wikipedia.org",
        "youtube.com",
        "youtu.be",
        "nptel.ac.in",
        "archive.nptel.ac.in",
        "ocw.mit.edu",
        "khanacademy.org",
        "freecodecamp.org",
        "geeksforgeeks.org",
        "docs.python.org",
        "developer.mozilla.org",
        "cp-algorithms.com",
        "visualgo.net",
        "stanford.edu",
        "mit.edu",
        "harvard.edu",
        "pytorch.org",
        "react.dev",
        "fastapi.tiangolo.com",
    }
)


@dataclass(slots=True)
class CandidateResource:
    title: str
    url: str
    domain: str
    resource_type: str
    snippet: str


def extract_domain(url: str) -> str:
    host = (urlparse(url).netloc or "").lower().split(":")[0]
    return host[4:] if host.startswith("www.") else host


def is_trusted_url(url: str) -> tuple[bool, str]:
    """Return (is_allowed, normalized_domain) if URL matches TRUSTED_DOMAINS."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"}:
        return False, ""
    domain = extract_domain(url)
    if not domain:
        return False, ""
    allowed = any(domain == td or domain.endswith(f".{td}") for td in TRUSTED_DOMAINS)
    return allowed, domain


def classify_resource_type(domain: str) -> str:
    if domain in {"youtube.com", "youtu.be"}:
        return "video"
    if domain in {"docs.python.org", "developer.mozilla.org", "react.dev", "fastapi.tiangolo.com", "pytorch.org"}:
        return "docs"
    if domain in {"nptel.ac.in", "archive.nptel.ac.in", "ocw.mit.edu", "khanacademy.org", "freecodecamp.org"}:
        return "course"
    return "article"


def _dedupe_candidates(items: list[CandidateResource]) -> list[CandidateResource]:
    seen: set[str] = set()
    out: list[CandidateResource] = []
    for item in items:
        norm_url = item.url.strip().rstrip("/")
        if norm_url not in seen:
            seen.add(norm_url)
            out.append(item)
    return out


async def _fetch_wikipedia_candidate(concept_name: str) -> CandidateResource | None:
    headers = {"User-Agent": "SocraticLearningPlatform/1.0 (student-project)"}
    try:
        async with httpx.AsyncClient(timeout=4.0, headers=headers) as client:
            search = await client.get(
                "https://en.wikipedia.org/w/api.php",
                params={
                    "action": "query",
                    "list": "search",
                    "srsearch": concept_name,
                    "format": "json",
                    "srlimit": 1,
                },
            )
            search.raise_for_status()
            hits = search.json().get("query", {}).get("search", [])
            if not hits:
                return None
            title = hits[0]["title"]
            page_url = f"https://en.wikipedia.org/wiki/{title.replace(' ', '_')}"
            summary = await client.get(
                f"https://en.wikipedia.org/api/rest_v1/page/summary/{quote_plus(title)}"
            )
            snippet = ""
            if summary.status_code == 200:
                snippet = (summary.json().get("extract") or "")[:240]
            return CandidateResource(
                title=f"{title} — Wikipedia",
                url=page_url,
                domain="en.wikipedia.org",
                resource_type="article",
                snippet=snippet or f"Encyclopedia overview of {concept_name}.",
            )
    except Exception:
        return None


def _ddgs_trusted_sync(concept_name: str, topic_title: str) -> list[CandidateResource]:
    found: list[CandidateResource] = []
    queries = [
        f"{concept_name} {topic_title} site:wikipedia.org OR site:geeksforgeeks.org OR site:khanacademy.org OR site:ocw.mit.edu",
        f"{concept_name} {topic_title} lecture site:youtube.com OR site:nptel.ac.in OR site:freecodecamp.org",
    ]
    for q in queries:
        try:
            results = DDGS().text(q, max_results=5)
            for item in results or []:
                href = (item.get("href") or "").strip()
                allowed, domain = is_trusted_url(href)
                if not allowed:
                    continue
                found.append(
                    CandidateResource(
                        title=(item.get("title") or concept_name)[:240],
                        url=href,
                        domain=domain,
                        resource_type=classify_resource_type(domain),
                        snippet=(item.get("body") or "")[:240],
                    )
                )
        except Exception:
            continue
    return found


def _fallback_curated_candidates(concept_name: str, topic_title: str) -> list[CandidateResource]:
    q = quote_plus(f"{concept_name} {topic_title}")
    slug = quote_plus(concept_name.replace(" ", "_"))
    return [
        CandidateResource(
            title=f"{concept_name} — Wikipedia Reference",
            url=f"https://en.wikipedia.org/wiki/{slug}",
            domain="en.wikipedia.org",
            resource_type="article",
            snippet=f"Conceptual overview, properties, and examples of {concept_name}.",
        ),
        CandidateResource(
            title=f"{concept_name} — MIT OpenCourseWare Search",
            url=f"https://ocw.mit.edu/search/?q={q}",
            domain="ocw.mit.edu",
            resource_type="course",
            snippet=f"Open university lecture notes and problem sets covering {concept_name}.",
        ),
        CandidateResource(
            title=f"{concept_name} — Khan Academy",
            url=f"https://www.khanacademy.org/search?page_search_query={q}",
            domain="khanacademy.org",
            resource_type="course",
            snippet=f"Interactive lessons and practice exercises on {concept_name}.",
        ),
        CandidateResource(
            title=f"{concept_name} — NPTEL / YouTube Lectures",
            url=f"https://www.youtube.com/results?search_query={q}",
            domain="youtube.com",
            resource_type="video",
            snippet=f"Video walkthroughs and lecture explanations for {concept_name}.",
        ),
    ]


async def search_trusted_candidates(concept_name: str, topic_title: str) -> list[CandidateResource]:
    """Gather deduplicated allow-listed resources for a roadmap concept."""
    wiki_task = asyncio.create_task(_fetch_wikipedia_candidate(concept_name))
    ddg_task = asyncio.to_thread(_ddgs_trusted_sync, concept_name, topic_title)
    wiki_hit, ddg_hits = await asyncio.gather(wiki_task, ddg_task)

    combined: list[CandidateResource] = []
    if wiki_hit:
        combined.append(wiki_hit)
    combined.extend(ddg_hits)
    combined = _dedupe_candidates(combined)

    if len(combined) < 3:
        combined.extend(_fallback_curated_candidates(concept_name, topic_title))
        combined = _dedupe_candidates(combined)

    return combined[:8]


def _heuristic_score(concept_name: str, candidate: CandidateResource) -> float:
    terms = {t for t in concept_name.lower().split() if len(t) > 2}
    hay = f"{candidate.title} {candidate.snippet}".lower()
    overlap = sum(1 for t in terms if t in hay)
    base = 0.55 + (0.12 * min(overlap, 3))
    if candidate.domain in {"en.wikipedia.org", "ocw.mit.edu", "nptel.ac.in", "khanacademy.org"}:
        base += 0.08
    return round(min(0.98, base), 2)


async def score_candidates(
    llm: LLMClient,
    concept_name: str,
    description: str,
    candidates: list[CandidateResource],
) -> list[tuple[CandidateResource, float]]:
    """Score candidates with LLMClient (falling back to lexical heuristics if offline)."""
    if not candidates:
        return []

    listing = "\n".join(
        f"[{i}] {c.title} ({c.domain}) — {c.snippet}" for i, c in enumerate(candidates)
    )
    messages = [
        {"role": "system", "content": load_prompt("content_generation")},
        {
            "role": "user",
            "content": f"Concept: {concept_name}\nDescription: {description}\n\nCandidates:\n{listing}",
        },
    ]

    score_map: dict[int, float] = {}
    try:
        parsed = await llm.generate_json(messages, schema=ResourceScoreList, task="json", temperature=0.1)
        for item in parsed.scores:
            if 0 <= item.index < len(candidates):
                score_map[item.index] = round(float(item.relevance_score), 2)
    except (LLMClientError, Exception):
        pass

    scored = [
        (cand, score_map.get(idx, _heuristic_score(concept_name, cand)))
        for idx, cand in enumerate(candidates)
    ]
    scored.sort(key=lambda pair: pair[1], reverse=True)
    return scored[:5]


async def curate_resources_for_concept(
    db: AsyncSession,
    llm: LLMClient,
    *,
    user_id: int,
    concept: Concept,
    topic_title: str,
    force_refresh: bool = False,
) -> list[Resource]:
    """Return cached resources for concept or search, score, and cache 3-5 trusted links."""
    if not force_refresh:
        existing = list(
            (
                await db.scalars(
                    select(Resource)
                    .where(Resource.user_id == user_id, Resource.concept_id == concept.id)
                    .order_by(Resource.relevance_score.desc(), Resource.id.asc())
                )
            ).all()
        )
        if existing:
            return existing

    candidates = await search_trusted_candidates(concept.name, topic_title)
    scored = await score_candidates(llm, concept.name, concept.description, candidates)

    if force_refresh:
        await db.execute(
            delete(Resource).where(
                Resource.user_id == user_id,
                Resource.concept_id == concept.id,
                Resource.ingested_source_id.is_(None),
            )
        )
        await db.flush()

    existing_urls = set(
        (
            await db.scalars(
                select(Resource.url).where(Resource.user_id == user_id, Resource.concept_id == concept.id)
            )
        ).all()
    )

    for cand, score in scored:
        if cand.url in existing_urls:
            continue
        db.add(
            Resource(
                user_id=user_id,
                concept_id=concept.id,
                title=cand.title[:250],
                url=cand.url[:1020],
                domain=cand.domain[:120],
                resource_type=cand.resource_type,
                snippet=cand.snippet[:500],
                relevance_score=score,
                is_done=False,
                is_alive=True,
            )
        )
        existing_urls.add(cand.url)

    await db.commit()
    return list(
        (
            await db.scalars(
                select(Resource)
                .where(Resource.user_id == user_id, Resource.concept_id == concept.id)
                .order_by(Resource.relevance_score.desc(), Resource.id.asc())
            )
        ).all()
    )


async def check_links_for_concept(
    db: AsyncSession,
    *,
    user_id: int,
    concept_id: int,
) -> list[Resource]:
    """Verify HTTP reachability of cached resources for a concept."""
    rows = list(
        (
            await db.scalars(
                select(Resource)
                .where(Resource.user_id == user_id, Resource.concept_id == concept_id)
                .order_by(Resource.relevance_score.desc(), Resource.id.asc())
            )
        ).all()
    )
    if not rows:
        return []

    headers = {"User-Agent": "SocraticLearningPlatform/1.0 (link-checker)"}
    now = datetime.now(timezone.utc)
    async with httpx.AsyncClient(timeout=4.0, follow_redirects=True, headers=headers) as client:
        for res in rows:
            alive = False
            try:
                resp = await client.head(res.url)
                if resp.status_code == 405:
                    resp = await client.get(res.url)
                alive = resp.status_code < 400
            except Exception:
                alive = False
            res.is_alive = alive
            res.last_checked_at = now

    await db.commit()
    return rows
