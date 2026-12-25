"""Document extraction utilities for PDF and DOCX legal files."""

from collections import Counter
from dataclasses import dataclass
import io
from pathlib import Path
import re

from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph
from PIL import Image
import pymupdf
import pytesseract

_STANDALONE_PAGE_NUM_RE = re.compile(
    r"^(?:page\s*\d+(?:\s*(?:of|/)\s*\d+)?|[-–—\[]?\s*\d{1,4}\s*[-–—\]]?)$",
    re.IGNORECASE,
)


@dataclass
class ExtractedBlock:
    """Stores one extracted text block along with its page number and style."""

    text: str
    page: int
    style: str = "Normal"
    is_heading: bool = False


def _ocr_pdf_page(page: pymupdf.Page) -> str:
    """Render a PDF page as a grayscale image and extract text using Tesseract OCR."""
    # Render at 300 DPI in grayscale so small or noisy scanned text is sharp for OCR.
    pixmap = page.get_pixmap(dpi=300)
    image = Image.open(io.BytesIO(pixmap.tobytes("png"))).convert("L")
    return pytesseract.image_to_string(image)


def _normalize_header_footer_key(line: str) -> str:
    """Normalize digits so 'Page 1 of 5' and 'Page 2 of 5' share the same key."""
    return re.sub(r"\d+", "#", line.strip().lower())


def _strip_pdf_headers_and_footers(pages: list[tuple[int, str]]) -> list[tuple[int, str]]:
    """Remove standalone page numbers and repeating headers/footers across PDF pages."""
    if not pages:
        return pages

    edge_counts: Counter[str] = Counter()
    if len(pages) >= 3:
        for _, text in pages:
            lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
            if not lines:
                continue
            for edge_line in {lines[0], lines[-1]}:
                if len(edge_line) <= 85:
                    edge_counts[_normalize_header_footer_key(edge_line)] += 1

    min_repeat = max(2, len(pages) // 2)
    repeating_keys = {k for k, cnt in edge_counts.items() if cnt >= min_repeat}

    cleaned_pages: list[tuple[int, str]] = []
    for page_num, text in pages:
        lines = text.splitlines()
        non_empty_indices = [i for i, ln in enumerate(lines) if ln.strip()]
        if non_empty_indices:
            first_idx = non_empty_indices[0]
            last_idx = non_empty_indices[-1]
            for idx in {first_idx, last_idx}:
                candidate = lines[idx].strip()
                if _STANDALONE_PAGE_NUM_RE.match(candidate) or (
                    _normalize_header_footer_key(candidate) in repeating_keys
                ):
                    lines[idx] = ""

        # Also remove standalone "Page N of M" lines anywhere on a page.
        kept_lines = [
            ln for ln in lines if not _STANDALONE_PAGE_NUM_RE.match(ln.strip())
        ]
        cleaned_text = "\n".join(kept_lines).strip()
        if cleaned_text:
            cleaned_pages.append((page_num, cleaned_text))

    return cleaned_pages


def extract_pdf(path: Path) -> list[ExtractedBlock]:
    """Extract text in reading order per PDF page, using OCR on image-only pages."""
    raw_pages: list[tuple[int, str]] = []

    with pymupdf.open(path) as pdf_doc:
        for page_number, page in enumerate(pdf_doc, start=1):
            # Extract blocks sorted by visual reading order to handle multi-column layouts.
            text_blocks = [
                blk[4].strip()
                for blk in page.get_text("blocks", sort=True)
                if blk[6] == 0 and blk[4].strip()
            ]
            text = "\n".join(text_blocks)

            # If the page has no selectable text (likely a scanned image), run OCR.
            if not text.strip():
                text = _ocr_pdf_page(page)

            if text.strip():
                raw_pages.append((page_number, text))

    cleaned_pages = _strip_pdf_headers_and_footers(raw_pages)
    return [
        ExtractedBlock(text=text, page=page_num, style="PDFPage", is_heading=False)
        for page_num, text in cleaned_pages
    ]


def _paragraph_starts_new_page(paragraph: Paragraph) -> bool:
    """Return True if a DOCX paragraph contains an explicit page break."""
    if paragraph.paragraph_format.page_break_before:
        return True

    # Word stores manual page breaks as <w:br w:type="page"/> inside paragraph XML.
    for element in paragraph._element.iter():
        if element.tag.endswith("}br") and element.get(
            "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}type"
        ) == "page":
            return True

    return False


def _paragraph_is_bold_heading(paragraph: Paragraph, text: str) -> bool:
    """Detect short all-bold DOCX paragraphs used as headings without Heading styles."""
    if len(text) > 80 or len(text.split()) > 10 or text.endswith("."):
        return False
    runs = [r for r in paragraph.runs if r.text.strip()]
    return bool(runs) and all(bool(r.bold) for r in runs)


def _extract_table_lines(table: Table) -> str:
    """Flatten a DOCX table into readable lines while avoiding duplicate merged cells."""
    row_lines: list[str] = []
    for row in table.rows:
        cells: list[str] = []
        for cell in row.cells:
            cell_text = " ".join(cell.text.split())
            if cell_text and (not cells or cells[-1] != cell_text):
                cells.append(cell_text)
        if not cells:
            continue
        if len(cells) == 2:
            row_lines.append(f"{cells[0].rstrip(':')}: {cells[1]}")
        else:
            row_lines.append(" | ".join(cells))
    return "\n".join(row_lines)


def extract_docx(path: Path) -> list[ExtractedBlock]:
    """Extract paragraphs (with heading styles) and tables in document order from DOCX."""
    doc = Document(path)
    blocks: list[ExtractedBlock] = []
    current_page = 1

    # Walk body children in exact document order so paragraphs and tables stay aligned.
    for child in doc.element.body:
        if child.tag.endswith("}p"):
            paragraph = Paragraph(child, doc)
            if _paragraph_starts_new_page(paragraph):
                current_page += 1

            text = paragraph.text.strip()
            if not text:
                continue

            style_name = paragraph.style.name if paragraph.style else "Normal"
            is_heading = (
                style_name.startswith("Heading")
                or style_name == "Title"
                or _paragraph_is_bold_heading(paragraph, text)
            )
            blocks.append(
                ExtractedBlock(
                    text=text,
                    page=current_page,
                    style=style_name,
                    is_heading=is_heading,
                )
            )
        elif child.tag.endswith("}tbl"):
            table_text = _extract_table_lines(Table(child, doc))
            if table_text.strip():
                blocks.append(
                    ExtractedBlock(
                        text=table_text,
                        page=current_page,
                        style="Table",
                        is_heading=False,
                    )
                )

    return blocks


def extract_document(path: str | Path) -> list[ExtractedBlock]:
    """Load a PDF or DOCX file and return extracted text blocks with metadata."""
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"Document not found: {file_path}")

    suffix = file_path.suffix.lower()
    if suffix == ".pdf":
        return extract_pdf(file_path)
    if suffix == ".docx":
        return extract_docx(file_path)

    raise ValueError(f"Unsupported file type '{suffix}'. Expected .pdf or .docx.")
