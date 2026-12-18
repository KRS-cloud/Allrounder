"""Upload safety checks. A file is accepted only if ALL checks pass:

1. Extension is one of pdf / docx / pptx / txt.
2. Size is above 0 and within the limit.
3. The real content matches the extension (we read the file's "magic bytes";
   renaming virus.exe to notes.pdf does not get past this).
4. Office files: no macros, no zip bombs (too many entries / huge uncompressed size).
5. PDFs: not password-protected, no embedded JavaScript or auto-launch actions.
6. Text files: real text (UTF-8), no binary bytes.
"""
import io
import zipfile

from werkzeug.utils import secure_filename


class UploadError(ValueError):
    """Raised with a message that is safe to show to the student."""


MAX_ZIP_ENTRIES = 3000
MAX_ZIP_UNCOMPRESSED = 150 * 1024 * 1024
MAX_ZIP_RATIO = 200
PDF_DANGEROUS_MARKERS = (b"/JavaScript", b"/JS ", b"/JS(", b"/Launch")


def clean_display_name(filename: str) -> str:
    name = secure_filename(filename or "")
    return name[:255] or "document"


def get_extension(filename: str) -> str:
    name = filename or ""
    if "." not in name:
        return ""
    return name.rsplit(".", 1)[1].lower()


def validate_upload(filename: str, data: bytes, allowed: set, max_size: int) -> str:
    """Return the checked extension, or raise UploadError."""
    ext = get_extension(filename)
    if ext not in allowed:
        raise UploadError("Only PDF, DOCX, PPTX and TXT files are allowed.")
    if not data:
        raise UploadError("The file is empty.")
    if len(data) > max_size:
        raise UploadError(f"The file is too large. The limit is {max_size // (1024 * 1024)} MB.")

    if ext == "pdf":
        _check_pdf(data)
    elif ext in ("docx", "pptx"):
        _check_office_zip(data, ext)
    elif ext == "txt":
        _check_text(data)
    return ext


def _check_pdf(data: bytes):
    if b"%PDF-" not in data[:1024]:
        raise UploadError("This file is not a real PDF.")
    if any(marker in data for marker in PDF_DANGEROUS_MARKERS):
        raise UploadError("This PDF contains scripts or launch actions, so it was blocked for safety.")
    import pymupdf as fitz

    try:
        with fitz.open(stream=data, filetype="pdf") as doc:
            if doc.needs_pass or doc.is_encrypted:
                raise UploadError("Password-protected PDFs are not supported.")
            if doc.page_count == 0:
                raise UploadError("This PDF has no pages.")
    except UploadError:
        raise
    except Exception as exc:  # corrupted file
        raise UploadError("This PDF could not be opened. It may be damaged.") from exc


def _check_office_zip(data: bytes, ext: str):
    if not data.startswith(b"PK\x03\x04"):
        raise UploadError(f"This file is not a real .{ext} file.")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            infos = zf.infolist()
            names = {i.filename for i in infos}
            if len(infos) > MAX_ZIP_ENTRIES:
                raise UploadError("This file has too many internal parts.")
            total = sum(i.file_size for i in infos)
            packed = sum(i.compress_size for i in infos) or 1
            if total > MAX_ZIP_UNCOMPRESSED or total / packed > MAX_ZIP_RATIO:
                raise UploadError("This file expands to an unsafe size, so it was blocked.")
            if any(n.startswith("/") or ".." in n.split("/") for n in names):
                raise UploadError("This file has unsafe internal paths.")
            if "[Content_Types].xml" not in names:
                raise UploadError(f"This file is not a real .{ext} file.")
            needed = "word/document.xml" if ext == "docx" else "ppt/presentation.xml"
            if needed not in names:
                raise UploadError(f"This file is not a real .{ext} file.")
            if any(n.lower().endswith("vbaproject.bin") for n in names):
                raise UploadError("Files with macros are not allowed.")
    except zipfile.BadZipFile as exc:
        raise UploadError(f"This .{ext} file is damaged.") from exc


def _check_text(data: bytes):
    if b"\x00" in data:
        raise UploadError("This does not look like a plain text file.")
    try:
        data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise UploadError("Text files must be saved as UTF-8.") from exc
