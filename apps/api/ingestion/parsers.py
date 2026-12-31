"""Source parsers for YouTube transcripts, PDF files, course pastes, and study notes."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from urllib.parse import parse_qs, urlparse

from pypdf import PdfReader
from youtube_transcript_api import YouTubeTranscriptApi

_YT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")


class TranscriptUnavailableError(RuntimeError):
    """Raised when a YouTube video has no accessible captions and no pasted fallback."""


@dataclass(slots=True)
class ParsedSegment:
    """Normalized segment extracted from any learning source."""

    text: str
    start_time: float | None = None
    end_time: float | None = None
    page: int | None = None
    platform_label: str | None = None


def extract_youtube_video_id(url: str) -> str | None:
    """Extract the 11-character YouTube video ID from standard, short, embed, or shorts URLs."""
    raw = url.strip()
    if _YT_ID_RE.match(raw):
        return raw
    parsed = urlparse(raw)
    host = (parsed.netloc or "").lower()
    if "youtu.be" in host:
        vid = parsed.path.strip("/").split("/")[0]
        return vid if _YT_ID_RE.match(vid) else None
    if "youtube.com" in host:
        qs = parse_qs(parsed.query)
        if "v" in qs and _YT_ID_RE.match(qs["v"][0]):
            return qs["v"][0]
        parts = [p for p in parsed.path.split("/") if p]
        if len(parts) >= 2 and parts[0] in {"embed", "shorts", "live"} and _YT_ID_RE.match(parts[1]):
            return parts[1]
    return None


def format_timestamp(seconds: float | None) -> str:
    """Format seconds as M:SS or H:MM:SS for clickable YouTube chips."""
    if seconds is None:
        return "0:00"
    total = max(0, int(seconds))
    hrs, rem = divmod(total, 3600)
    mins, secs = divmod(rem, 60)
    if hrs:
        return f"{hrs}:{mins:02d}:{secs:02d}"
    return f"{mins}:{secs:02d}"


def parse_youtube_transcript(url: str, fallback_text: str | None = None) -> list[ParsedSegment]:
    """Fetch timestamped YouTube captions via youtube-transcript-api, or fall back to pasted text."""
    video_id = extract_youtube_video_id(url)
    if not video_id:
        raise ValueError("Invalid YouTube URL. Expected a watch, youtu.be, or shorts link.")

    try:
        api = YouTubeTranscriptApi()
        fetched = api.fetch(video_id, languages=("en", "en-US", "en-GB", "hi"))
        segments: list[ParsedSegment] = []
        for snippet in fetched:
            text = (snippet.text or "").replace("\n", " ").strip()
            if not text:
                continue
            start = float(snippet.start)
            dur = float(snippet.duration or 0.0)
            segments.append(ParsedSegment(text=text, start_time=start, end_time=start + dur))
        if segments:
            return segments
    except Exception as exc:
        if fallback_text and fallback_text.strip():
            return parse_plain_text(fallback_text, platform_label="YouTube (pasted transcript)")
        raise TranscriptUnavailableError(
            f"Could not fetch captions for YouTube video '{video_id}' ({exc}). "
            "If captions are disabled, please paste the transcript text directly."
        ) from exc

    if fallback_text and fallback_text.strip():
        return parse_plain_text(fallback_text, platform_label="YouTube (pasted transcript)")
    raise TranscriptUnavailableError(
        "This YouTube video returned an empty transcript. Please paste the transcript text."
    )


def parse_pdf_bytes(data: bytes) -> list[ParsedSegment]:
    """Extract text page by page from an uploaded PDF binary."""
    reader = PdfReader(io.BytesIO(data))
    segments: list[ParsedSegment] = []
    for idx, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if text:
            segments.append(ParsedSegment(text=text, page=idx))
    if not segments:
        raise ValueError("No readable text found in PDF (scanned PDFs require OCR in Module 5).")
    return segments


def parse_plain_text(text: str, platform_label: str | None = None) -> list[ParsedSegment]:
    """Normalize pasted study notes or Udemy/Coursera course text into segments."""
    cleaned = text.replace("\r\n", "\n").strip()
    if not cleaned:
        raise ValueError("Source text cannot be empty.")
    paragraphs = [p.strip() for p in re.split(r"\n{2,}", cleaned) if p.strip()]
    if not paragraphs:
        paragraphs = [cleaned]
    return [ParsedSegment(text=p, platform_label=platform_label) for p in paragraphs]
