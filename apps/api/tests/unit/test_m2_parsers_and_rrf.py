"""Unit tests for M2 parsers, metadata-preserving chunker, RRF fusion, and DAG cycle breaking."""

from __future__ import annotations

import sys
from pathlib import Path

import networkx as nx

API_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(API_DIR))

from core.graph import ensure_dag  # noqa: E402
from core.retrieval import rrf  # noqa: E402
from ingestion.chunker import chunk_segments  # noqa: E402
from ingestion.parsers import ParsedSegment, extract_youtube_video_id, format_timestamp  # noqa: E402


def test_youtube_id_and_timestamp_formatting() -> None:
    assert extract_youtube_video_id("https://www.youtube.com/watch?v=pYT9F8_LFTM") == "pYT9F8_LFTM"
    assert extract_youtube_video_id("https://youtu.be/pYT9F8_LFTM?t=45") == "pYT9F8_LFTM"
    assert extract_youtube_video_id("https://www.youtube.com/shorts/abcdefghijk") == "abcdefghijk"
    assert format_timestamp(272) == "4:32"
    assert format_timestamp(370) == "6:10"


def test_chunk_segments_preserves_youtube_timestamps_and_pdf_pages() -> None:
    yt_segs = [
        ParsedSegment(text="word " * 180, start_time=10.0, end_time=120.0),
        ParsedSegment(text="tree " * 180, start_time=120.0, end_time=250.0),
    ]
    yt_chunks = chunk_segments(yt_segs, target_words=320, overlap_words=30)
    assert len(yt_chunks) >= 1
    assert yt_chunks[0].start_time == 10.0
    assert yt_chunks[0].end_time == 250.0

    pdf_segs = [
        ParsedSegment(text="Page one concepts about hashing.", page=1),
        ParsedSegment(text="Page two concepts about probing.", page=2),
    ]
    pdf_chunks = chunk_segments(pdf_segs, target_words=320, overlap_words=30)
    assert [c.page for c in pdf_chunks] == [1, 2]


def test_rrf_prioritizes_items_appearing_across_multiple_rankers() -> None:
    fused = rrf([[10, 20, 30], [20, 40, 10], [20, 50]])
    assert fused[0] == 20
    assert fused[1] == 10


def test_ensure_dag_breaks_cycle() -> None:
    g = nx.DiGraph()
    g.add_edges_from([(1, 2), (2, 3), (3, 1)])
    dag = ensure_dag(g)
    assert nx.is_directed_acyclic_graph(dag)
