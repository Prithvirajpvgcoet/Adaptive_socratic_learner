"""Metadata-preserving overlapping text chunker (300-500 token target)."""

from __future__ import annotations

from dataclasses import dataclass

from ingestion.parsers import ParsedSegment


@dataclass(slots=True)
class TextChunk:
    """Chunk ready for embedding and BM25 indexing."""

    chunk_index: int
    text: str
    start_time: float | None = None
    end_time: float | None = None
    page: int | None = None
    platform_label: str | None = None


def _split_long_words(words: list[str], target_words: int, overlap_words: int) -> list[list[str]]:
    if len(words) <= target_words:
        return [words]
    step = max(1, target_words - overlap_words)
    slices: list[list[str]] = []
    for start in range(0, len(words), step):
        part = words[start : start + target_words]
        if part:
            slices.append(part)
        if start + target_words >= len(words):
            break
    return slices


def chunk_segments(
    segments: list[ParsedSegment],
    *,
    target_words: int = 320,
    overlap_words: int = 45,
) -> list[TextChunk]:
    """Merge short timed segments or split long pages into overlapping 300-400 word chunks."""
    if not segments:
        return []

    chunks: list[TextChunk] = []
    buf_words: list[str] = []
    buf_start: float | None = None
    buf_end: float | None = None
    buf_page: int | None = None
    buf_label: str | None = None

    def flush(keep_overlap: bool = True) -> None:
        nonlocal buf_words, buf_start, buf_end, buf_page, buf_label
        if not buf_words:
            return
        chunks.append(
            TextChunk(
                chunk_index=len(chunks),
                text=" ".join(buf_words),
                start_time=buf_start,
                end_time=buf_end,
                page=buf_page,
                platform_label=buf_label,
            )
        )
        if keep_overlap and overlap_words > 0 and len(buf_words) > overlap_words:
            buf_words = buf_words[-overlap_words:]
        else:
            buf_words = []
            buf_start = None
            buf_end = None

    for seg in segments:
        words = seg.text.split()
        if not words:
            continue

        # Flush cleanly if page boundary changes on PDFs
        if buf_words and seg.page is not None and buf_page is not None and seg.page != buf_page:
            flush(keep_overlap=False)

        if len(words) > target_words:
            if buf_words:
                flush(keep_overlap=False)
            for piece in _split_long_words(words, target_words, overlap_words):
                chunks.append(
                    TextChunk(
                        chunk_index=len(chunks),
                        text=" ".join(piece),
                        start_time=seg.start_time,
                        end_time=seg.end_time,
                        page=seg.page,
                        platform_label=seg.platform_label,
                    )
                )
            continue

        if not buf_words:
            buf_start = seg.start_time
            buf_page = seg.page
            buf_label = seg.platform_label
        elif buf_start is None and seg.start_time is not None:
            buf_start = seg.start_time

        buf_words.extend(words)
        if seg.end_time is not None:
            buf_end = seg.end_time
        if seg.platform_label and not buf_label:
            buf_label = seg.platform_label

        if len(buf_words) >= target_words:
            flush(keep_overlap=True)
            buf_start = seg.start_time
            buf_end = seg.end_time
            buf_page = seg.page
            buf_label = seg.platform_label

    if buf_words:
        flush(keep_overlap=False)
    return chunks
