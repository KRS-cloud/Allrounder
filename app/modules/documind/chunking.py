"""Split a document into overlapping chunks for search.

Rules:
- a chunk never crosses a page/slide boundary, so every chunk has ONE exact page reference;
- each chunk remembers the nearest heading above it (its section);
- about 900 characters per chunk, with the last sentence repeated at the start of the
  next chunk (overlap), so an idea split across two chunks is still found.
"""
from dataclasses import dataclass

from .parsers import Block
from .text_analysis import split_sentences

TARGET_CHARS = 900
MAX_CHARS = 1400


@dataclass
class Chunk:
    text: str
    page: int | None
    section: str | None


def build_chunks(blocks: list[Block]) -> list[Chunk]:
    chunks: list[Chunk] = []
    buf: list[str] = []
    buf_page = None
    section = None

    def flush(keep_overlap=True):
        nonlocal buf
        text = " ".join(buf).strip()
        if text:
            chunks.append(Chunk(text, buf_page, section))
        overlap = []
        if keep_overlap and text:
            last = split_sentences(text)[-1:] if split_sentences(text) else []
            if last and len(last[0]) < 300:
                overlap = last
        buf = overlap

    for block in blocks:
        if block.page != buf_page:
            flush(keep_overlap=False)
            buf_page = block.page
        if block.is_heading:
            if sum(len(b) for b in buf) > 200:
                flush(keep_overlap=False)
            else:
                buf = []
            section = block.text[:255]
            buf.append(block.text + ".")
            continue
        pieces = [block.text]
        if len(block.text) > MAX_CHARS:  # very long paragraph: split by sentences
            pieces, cur = [], ""
            for sent in split_sentences(block.text) or [block.text]:
                if cur and len(cur) + len(sent) > TARGET_CHARS:
                    pieces.append(cur)
                    cur = ""
                cur = f"{cur} {sent}".strip()
            if cur:
                pieces.append(cur)
        for piece in pieces:
            if buf and sum(len(b) for b in buf) + len(piece) > TARGET_CHARS:
                flush()
            buf.append(piece)
    flush(keep_overlap=False)
    # Drop chunks that are only a heading with no content.
    return [c for c in chunks if len(c.text.split()) >= 5]
