"""Text extraction for PDF, DOCX, PPTX and TXT.

Each parser returns a list of Blocks. A block is one paragraph (or line group)
with the page/slide it came from and whether it looks like a heading.
Keeping the page number on every block is what lets answers cite "Page 4"."""
import io
import re
import statistics
from dataclasses import dataclass


@dataclass
class Block:
    text: str
    page: int | None = None
    is_heading: bool = False


class ExtractionError(ValueError):
    """Message is safe to show to the student."""


def extract_blocks(data: bytes, ext: str, max_pdf_pages: int = 500) -> tuple[list[Block], int | None]:
    """Return (blocks, page_count)."""
    if ext == "pdf":
        return _pdf(data, max_pdf_pages)
    if ext == "docx":
        return _docx(data), None
    if ext == "pptx":
        return _pptx(data)
    if ext == "txt":
        return _txt(data), None
    raise ExtractionError("Unsupported file type.")


def _clean(text: str) -> str:
    text = text.replace("­", "").replace("\x0c", " ")
    text = re.sub(r"[ \t ]+", " ", text)
    return text.strip()


# ---------------- PDF ----------------
def _pdf(data: bytes, max_pages: int):
    import pymupdf as fitz

    blocks: list[Block] = []
    with fitz.open(stream=data, filetype="pdf") as doc:
        page_count = doc.page_count
        if page_count > max_pages:
            raise ExtractionError(f"PDFs with more than {max_pages} pages are not supported.")
        # First pass: collect lines with their font size.
        lines = []  # (page_no, text, size, bold)
        for page_no, page in enumerate(doc, start=1):
            for blk in page.get_text("dict").get("blocks", []):
                if blk.get("type") != 0:
                    continue
                for line in blk.get("lines", []):
                    spans = [s for s in line.get("spans", []) if s.get("text", "").strip()]
                    if not spans:
                        continue
                    text = _clean("".join(s["text"] for s in spans))
                    size = max(s["size"] for s in spans)
                    bold = all(s.get("flags", 0) & 16 for s in spans)
                    lines.append((page_no, text, size, bold, id(blk)))
    if not lines:
        raise ExtractionError("No text was found. This looks like a scanned (image-only) PDF. "
                              "OCR support is planned; for now please upload a PDF with selectable text.")

    body_size = statistics.median(size for _, _, size, _, _ in lines)
    current: list[str] = []
    current_page = None
    current_blk = None

    def flush():
        if current:
            blocks.append(Block(_join_lines(current), current_page))
            current.clear()

    for page_no, text, size, bold, blk_id in lines:
        is_heading = (len(text) <= 90 and len(text.split()) <= 12 and not text.endswith(".")
                      and (size >= body_size * 1.18 or (bold and size >= body_size)))
        if is_heading:
            flush()
            blocks.append(Block(text, page_no, True))
            current_page, current_blk = page_no, None
            continue
        if page_no != current_page or blk_id != current_blk:
            flush()
            current_page, current_blk = page_no, blk_id
        current.append(text)
    flush()
    return blocks, page_count


def _join_lines(lines: list[str]) -> str:
    out = ""
    for line in lines:
        if out.endswith("-") and line[:1].islower():
            out = out[:-1] + line  # re-join hyphenated words
        else:
            out = f"{out} {line}" if out else line
    return out


# ---------------- DOCX ----------------
def _docx(data: bytes):
    import docx

    try:
        document = docx.Document(io.BytesIO(data))
    except Exception as exc:
        raise ExtractionError("This DOCX file could not be read.") from exc
    blocks = []
    for para in document.paragraphs:
        text = _clean(para.text)
        if not text:
            continue
        style = (para.style.name if para.style is not None else "") or ""
        heading = style.lower().startswith(("heading", "title"))
        blocks.append(Block(text, None, heading))
    for table in document.tables:
        for row in table.rows:
            cells = []
            for cell in row.cells:
                cell_text = _clean(cell.text)
                if cell_text and cell_text not in cells:
                    cells.append(cell_text)
            if cells:
                blocks.append(Block(" | ".join(cells)))
    return blocks


# ---------------- PPTX ----------------
def _pptx(data: bytes):
    from pptx import Presentation

    try:
        prs = Presentation(io.BytesIO(data))
    except Exception as exc:
        raise ExtractionError("This PPTX file could not be read.") from exc
    blocks = []
    slide_count = 0
    for slide_no, slide in enumerate(prs.slides, start=1):
        slide_count = slide_no
        title_shape = slide.shapes.title
        if title_shape is not None and title_shape.has_text_frame:
            title = _clean(title_shape.text_frame.text)
            if title:
                blocks.append(Block(title, slide_no, True))
        for shape in slide.shapes:
            if shape is title_shape:
                continue
            if getattr(shape, "has_text_frame", False) and shape.has_text_frame:
                for para in shape.text_frame.paragraphs:
                    text = _clean("".join(run.text for run in para.runs))
                    if text:
                        blocks.append(Block(text, slide_no))
            if getattr(shape, "has_table", False) and shape.has_table:
                for row in shape.table.rows:
                    cells = [_clean(c.text) for c in row.cells if _clean(c.text)]
                    if cells:
                        blocks.append(Block(" | ".join(cells), slide_no))
        if slide.has_notes_slide:
            notes = _clean(slide.notes_slide.notes_text_frame.text)
            if notes:
                blocks.append(Block(notes, slide_no))
    return blocks, slide_count


# ---------------- TXT ----------------
SMALL_WORDS = {"a", "an", "and", "of", "the", "to", "in", "on", "for", "with", "or", "vs", "by"}


def _title_like(line: str) -> bool:
    words = [w for w in re.findall(r"[A-Za-z][\w'-]*", line)]
    big = [w for w in words if w.lower() not in SMALL_WORDS]
    return bool(big) and (line.isupper() or all(w[0].isupper() for w in big))


def _txt(data: bytes):
    text = data.decode("utf-8-sig")
    blocks = []
    for para in re.split(r"\n\s*\n", text):
        lines = [_clean(l) for l in para.splitlines() if _clean(l)]
        if not lines:
            continue
        first = lines[0]
        md_heading = first.startswith("#")
        looks_heading = (md_heading or (len(lines) > 1 and len(first) <= 70 and not first.endswith((".", ":", ",")) and
                         (_title_like(first) or re.match(r"^(\d+(\.\d+)*|unit|chapter)\b", first, re.I))))
        if looks_heading:
            blocks.append(Block(first.lstrip("#").strip(), None, True))
            lines = lines[1:]
            if not lines:
                continue
        if len(lines) == 1 and md_heading is False and len(lines[0]) <= 60 and _title_like(lines[0]) and len(para.splitlines()) == 1:
            blocks.append(Block(lines[0], None, True))
            continue
        blocks.append(Block(" ".join(lines)))
    return blocks
