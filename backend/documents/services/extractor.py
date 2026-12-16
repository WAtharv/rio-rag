"""Text extraction and normalization for PDF, DOCX, and TXT documents."""
from dataclasses import dataclass
from pathlib import Path
import re
import unicodedata

import docx
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph
import pymupdf


class DocumentExtractionError(Exception):
    """Raised when a document cannot be parsed or contains no usable text."""


@dataclass(frozen=True)
class ExtractedSegment:
    """Represents cleaned text belonging to a page (0 when page info is unavailable)."""

    page_number: int
    text: str


@dataclass(frozen=True)
class ExtractionResult:
    """Extraction output preserving page metadata when available."""

    segments: list[ExtractedSegment]
    page_count: int | None
    file_type: str


_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_HORIZONTAL_WS_RE = re.compile(r"[ \t\f\v]+")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")


def clean_text(text: str) -> str:
    """Normalize unicode, strip control characters, and tidy whitespace."""
    if not text:
        return ""
    normalized = unicodedata.normalize("NFKC", text)
    normalized = normalized.replace("\r\n", "\n").replace("\r", "\n")
    normalized = _CONTROL_CHARS_RE.sub("", normalized)
    lines = [_HORIZONTAL_WS_RE.sub(" ", line).strip() for line in normalized.split("\n")]
    joined = "\n".join(lines)
    joined = _MULTI_NEWLINE_RE.sub("\n\n", joined)
    return joined.strip()


def extract_text(file_path: Path | str, file_type: str) -> ExtractionResult:
    """Extract cleaned text and page metadata from PDF, DOCX, or TXT files."""
    path = Path(file_path)
    normalized_type = file_type.lower().lstrip(".")

    if not path.exists() or not path.is_file():
        raise DocumentExtractionError("Uploaded file could not be found on disk.")

    if normalized_type == "pdf":
        return _extract_pdf(path)
    if normalized_type == "docx":
        return _extract_docx(path)
    if normalized_type == "txt":
        return _extract_txt(path)

    raise DocumentExtractionError(f"Unsupported file format: .{normalized_type}")


def _extract_pdf(path: Path) -> ExtractionResult:
    try:
        pdf = pymupdf.open(str(path))
    except Exception as exc:
        raise DocumentExtractionError(
            "Unable to open this PDF file. It may be corrupted or invalid."
        ) from exc

    segments: list[ExtractedSegment] = []
    try:
        if pdf.is_encrypted and not pdf.authenticate(""):
            raise DocumentExtractionError(
                "This PDF is password-protected and cannot be indexed."
            )

        total_pages = len(pdf)
        if total_pages == 0:
            raise DocumentExtractionError("The uploaded PDF contains zero pages.")

        for page_index in range(total_pages):
            raw_text = pdf[page_index].get_text("text") or ""
            cleaned = clean_text(raw_text)
            if cleaned:
                segments.append(ExtractedSegment(page_number=page_index + 1, text=cleaned))
    except DocumentExtractionError:
        raise
    except Exception as exc:
        raise DocumentExtractionError(
            "Failed while reading text from the PDF file."
        ) from exc
    finally:
        pdf.close()

    if not segments:
        raise DocumentExtractionError(
            "No extractable text was found in this PDF. "
            "Scanned image-only PDFs without embedded text are not supported."
        )

    return ExtractionResult(segments=segments, page_count=total_pages, file_type="pdf")


def _paragraph_has_page_break(paragraph: Paragraph) -> bool:
    for elem in paragraph._p.iter():
        tag = elem.tag
        if tag == qn("w:lastRenderedPageBreak"):
            return True
        if tag == qn("w:br") and elem.get(qn("w:type")) == "page":
            return True
    return False


def _extract_table_lines(table: Table) -> list[str]:
    lines: list[str] = []
    for row in table.rows:
        cells = [clean_text(cell.text).replace("\n", " ") for cell in row.cells]
        non_empty = [c for c in cells if c]
        if non_empty:
            lines.append(" | ".join(non_empty))
    return lines


def _extract_docx(path: Path) -> ExtractionResult:
    try:
        doc = docx.Document(str(path))
    except Exception as exc:
        raise DocumentExtractionError(
            "Unable to open this DOCX file. It may be corrupted or not a valid Word document."
        ) from exc

    pages_content: list[tuple[int, list[str]]] = []
    current_page = 1
    current_blocks: list[str] = []
    explicit_breaks_found = False

    body = doc.element.body
    for child in body.iterchildren():
        if child.tag == qn("w:p"):
            para = Paragraph(child, doc)
            if _paragraph_has_page_break(para):
                explicit_breaks_found = True
                if current_blocks:
                    pages_content.append((current_page, current_blocks))
                    current_blocks = []
                current_page += 1

            cleaned = clean_text(para.text)
            if cleaned:
                current_blocks.append(cleaned)
        elif child.tag == qn("w:tbl"):
            table = Table(child, doc)
            table_lines = _extract_table_lines(table)
            if table_lines:
                current_blocks.append("\n".join(table_lines))

    if current_blocks:
        pages_content.append((current_page, current_blocks))

    if not pages_content:
        raise DocumentExtractionError("The uploaded DOCX file contains no readable text.")

    segments: list[ExtractedSegment] = []
    for page_num, blocks in pages_content:
        merged = clean_text("\n\n".join(blocks))
        if merged:
            # Only report page numbers when Word explicit/rendered page breaks exist
            effective_page = page_num if explicit_breaks_found else 0
            segments.append(ExtractedSegment(page_number=effective_page, text=merged))

    if not segments:
        raise DocumentExtractionError("The uploaded DOCX file contains no readable text.")

    page_count = current_page if explicit_breaks_found else None
    return ExtractionResult(segments=segments, page_count=page_count, file_type="docx")


def _extract_txt(path: Path) -> ExtractionResult:
    try:
        raw_bytes = path.read_bytes()
    except Exception as exc:
        raise DocumentExtractionError("Unable to read the uploaded text file.") from exc

    if not raw_bytes.strip():
        raise DocumentExtractionError("The uploaded TXT file is empty.")

    # Allow UTF-16 BOM, otherwise reject raw null bytes as binary content
    has_utf16_bom = raw_bytes.startswith((b"\xff\xfe", b"\xfe\xff"))
    if not has_utf16_bom and b"\x00" in raw_bytes:
        raise DocumentExtractionError(
            "The uploaded TXT file appears to contain binary data rather than plain text."
        )

    decoded: str | None = None
    for encoding in ("utf-8-sig", "utf-16", "cp1252", "latin-1"):
        try:
            decoded = raw_bytes.decode(encoding)
            break
        except UnicodeDecodeError:
            continue

    if decoded is None:
        raise DocumentExtractionError("Could not decode the TXT file as readable text.")

    cleaned = clean_text(decoded)
    if not cleaned:
        raise DocumentExtractionError("The uploaded TXT file contains no readable text.")

    return ExtractionResult(
        segments=[ExtractedSegment(page_number=0, text=cleaned)],
        page_count=None,
        file_type="txt",
    )
