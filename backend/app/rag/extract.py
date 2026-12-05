"""Gets the text out of an uploaded file (PDF, TXT or Markdown)."""

from pathlib import Path

from pypdf import PdfReader

NO_TEXT = (
    "No text could be extracted from this file. A scanned PDF holds only pictures of pages: "
    "use a file whose text you can select."
)


class ExtractionError(Exception):
    """The message is shown to the user."""


def _clean(text: str) -> str:
    # PostgreSQL cannot store the NUL character, and broken PDFs can produce invalid characters.
    return text.replace("\x00", "").encode("utf-8", "ignore").decode("utf-8").strip()


def extract_pages(path: Path, file_type: str) -> list[tuple[int | None, str]]:
    """The text of a file as (page number, text) pairs. Only PDFs have page numbers."""
    if file_type == "PDF":
        pages = _pdf_pages(path)
    else:
        try:
            pages = [(None, path.read_text(encoding="utf-8-sig"))]
        except UnicodeDecodeError:
            raise ExtractionError("This file is not UTF-8 text. Save it as UTF-8 and upload it again.") from None

    pages = [(number, _clean(text)) for number, text in pages]
    pages = [(number, text) for number, text in pages if text]
    if not pages:
        raise ExtractionError(NO_TEXT)
    return pages


def _pdf_pages(path: Path) -> list[tuple[int, str]]:
    try:
        reader = PdfReader(path)
        if reader.is_encrypted and not reader.decrypt(""):
            raise ExtractionError("This PDF is protected with a password. Upload a copy without one.")
        return [(number, page.extract_text() or "") for number, page in enumerate(reader.pages, start=1)]
    except ExtractionError:
        raise
    except Exception as error:  # damaged files can raise almost anything
        raise ExtractionError(f"This PDF could not be read ({type(error).__name__}). It may be damaged.") from error
