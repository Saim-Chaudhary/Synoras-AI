"""Cuts a document into overlapping pieces (chunks) small enough to embed and to quote."""

from dataclasses import dataclass

from langchain_text_splitters import RecursiveCharacterTextSplitter


@dataclass(frozen=True)
class Chunk:
    position: int  # 0, 1, 2, ... inside the document
    page_no: int | None
    text: str


def split_pages(pages: list[tuple[int | None, str]], size: int, overlap: int) -> list[Chunk]:
    """Each page is split on its own, so every chunk has exactly one page number to cite.
    The splitter prefers to cut at paragraphs, then lines, then spaces."""
    splitter = RecursiveCharacterTextSplitter(chunk_size=size, chunk_overlap=overlap)
    chunks: list[Chunk] = []
    for page_no, text in pages:
        for piece in splitter.split_text(text):
            chunks.append(Chunk(len(chunks), page_no, piece))
    return chunks
