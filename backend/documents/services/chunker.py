"""Configurable token-aware chunking with overlap and page metadata preservation."""
from dataclasses import dataclass
import re

from .extractor import ExtractedSegment


@dataclass(frozen=True)
class TextChunk:
    """A single text chunk ready for embedding and vector storage."""

    chunk_index: int
    text: str
    token_count: int
    page_number: int
    page_end: int


_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")
_FALLBACK_TOKEN_RE = re.compile(r"\w+|[^\w\s]")

_TIKTOKEN_ENCODER = None
_TIKTOKEN_CHECKED = False


def _get_encoder():
    global _TIKTOKEN_ENCODER, _TIKTOKEN_CHECKED
    if _TIKTOKEN_CHECKED:
        return _TIKTOKEN_ENCODER
    _TIKTOKEN_CHECKED = True
    try:
        import tiktoken

        _TIKTOKEN_ENCODER = tiktoken.get_encoding("cl100k_base")
    except Exception:
        # Offline environments without a cached tiktoken BPE file fall back cleanly
        _TIKTOKEN_ENCODER = None
    return _TIKTOKEN_ENCODER


def count_tokens(text: str) -> int:
    """Return approximate or BPE token count without failing when offline."""
    if not text:
        return 0
    encoder = _get_encoder()
    if encoder is not None:
        return len(encoder.encode(text, disallowed_special=()))
    # Heuristic close to BPE (~1.25x word/symbol tokens)
    pieces = _FALLBACK_TOKEN_RE.findall(text)
    if not pieces:
        return max(1, len(text) // 4)
    return max(1, int(round(len(pieces) * 1.15)))


def _split_oversized_unit(text: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    """Split an extra-long paragraph/sentence into bounded token windows."""
    words = text.split()
    if len(words) <= 1:
        # Fallback for single unbroken strings (e.g. long URLs/identifiers)
        approx_chars = max(50, chunk_size * 4)
        overlap_chars = min(approx_chars // 2, chunk_overlap * 4)
        step = max(1, approx_chars - overlap_chars)
        return [text[i : i + approx_chars] for i in range(0, len(text), step)]

    slices: list[str] = []
    start = 0
    while start < len(words):
        end = start
        current_words: list[str] = []
        while end < len(words):
            candidate = " ".join(current_words + [words[end]])
            if current_words and count_tokens(candidate) > chunk_size:
                break
            current_words.append(words[end])
            end += 1

        slices.append(" ".join(current_words))
        if end >= len(words):
            break

        # Walk backwards from end to build overlap window
        overlap_tokens = 0
        next_start = end
        while next_start > start + 1:
            candidate_tail = " ".join(words[next_start - 1 : end])
            tok = count_tokens(candidate_tail)
            if tok > chunk_overlap:
                break
            overlap_tokens = tok
            next_start -= 1
            if overlap_tokens >= chunk_overlap:
                break

        start = next_start if next_start > start else end

    return slices


def _segments_to_units(
    segments: list[ExtractedSegment],
    chunk_size: int,
    chunk_overlap: int,
) -> list[tuple[int, str, int]]:
    """Break extracted segments into (page_number, unit_text, token_count) items."""
    units: list[tuple[int, str, int]] = []

    for segment in segments:
        paragraphs = [p.strip() for p in re.split(r"\n{2,}", segment.text) if p.strip()]
        for para in paragraphs:
            para_tokens = count_tokens(para)
            if para_tokens <= chunk_size:
                units.append((segment.page_number, para, para_tokens))
                continue

            # Split large paragraphs at sentence/newline boundaries
            sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(para) if s.strip()]
            for sentence in sentences:
                sent_tokens = count_tokens(sentence)
                if sent_tokens <= chunk_size:
                    units.append((segment.page_number, sentence, sent_tokens))
                else:
                    for sub in _split_oversized_unit(sentence, chunk_size, chunk_overlap):
                        units.append((segment.page_number, sub, count_tokens(sub)))

    return units


def chunk_segments(
    segments: list[ExtractedSegment],
    chunk_size: int = 800,
    chunk_overlap: int = 120,
) -> list[TextChunk]:
    """Combine extracted page segments into overlapping token-bounded chunks."""
    if not segments:
        return []

    chunk_size = max(50, int(chunk_size))
    chunk_overlap = max(0, min(int(chunk_overlap), chunk_size - 1))

    units = _segments_to_units(segments, chunk_size, chunk_overlap)
    if not units:
        return []

    chunks: list[TextChunk] = []
    start_idx = 0
    total_units = len(units)

    while start_idx < total_units:
        current_texts: list[str] = []
        current_pages: list[int] = []
        end_idx = start_idx

        while end_idx < total_units:
            page_num, unit_text, _ = units[end_idx]
            candidate_text = (
                unit_text if not current_texts else "\n\n".join(current_texts + [unit_text])
            )
            candidate_tokens = count_tokens(candidate_text)
            if current_texts and candidate_tokens > chunk_size:
                break
            current_texts.append(unit_text)
            current_pages.append(page_num)
            end_idx += 1

        chunk_text = "\n\n".join(current_texts).strip()
        if chunk_text:
            valid_pages = [p for p in current_pages if p > 0]
            page_start = valid_pages[0] if valid_pages else 0
            page_end = valid_pages[-1] if valid_pages else 0
            chunks.append(
                TextChunk(
                    chunk_index=len(chunks),
                    text=chunk_text,
                    token_count=count_tokens(chunk_text),
                    page_number=page_start,
                    page_end=page_end,
                )
            )

        if end_idx >= total_units:
            break

        if chunk_overlap <= 0:
            start_idx = end_idx
            continue

        # Carry trailing units up to chunk_overlap tokens while ensuring forward progress
        next_start = end_idx
        overlap_accum: list[str] = []
        while next_start > start_idx + 1:
            candidate_unit = units[next_start - 1][1]
            trial = "\n\n".join([candidate_unit] + overlap_accum)
            if count_tokens(trial) > chunk_overlap:
                break
            overlap_accum.insert(0, candidate_unit)
            next_start -= 1

        start_idx = next_start if next_start > start_idx else end_idx

    return chunks
