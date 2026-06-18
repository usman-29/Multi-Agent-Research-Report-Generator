from __future__ import annotations

from pathlib import Path

from backend.core.logging_config import get_logger

logger = get_logger(__name__)

_CHUNK_SIZE = 1_000
_CHUNK_OVERLAP = 150
_SUPPORTED_RICH = {".pdf", ".docx", ".pptx"}
_SUPPORTED_PLAIN = {".txt", ".md"}


def _sliding_chunks(text: str, size: int = _CHUNK_SIZE, overlap: int = _CHUNK_OVERLAP) -> list[str]:
    if len(text) <= size:
        return [text.strip()] if text.strip() else []
    chunks, start = [], 0
    while start < len(text):
        chunk = text[start : start + size].strip()
        if chunk:
            chunks.append(chunk)
        start += size - overlap
    return chunks


def parse_document(file_path: str) -> list[str]:
    """
    Parse a document and return text chunks ready for embedding.
    Uses Docling for PDF/DOCX/PPTX; plain read for TXT/MD.
    Returns [] on any failure so the pipeline degrades gracefully.
    """
    path = Path(file_path)
    suffix = path.suffix.lower()

    try:
        if suffix in _SUPPORTED_RICH:
            from docling.document_converter import DocumentConverter

            result = DocumentConverter().convert(str(path))
            text = result.document.export_to_markdown()

        elif suffix in _SUPPORTED_PLAIN:
            text = path.read_text(encoding="utf-8", errors="ignore")

        else:
            logger.warning("unsupported_file_type", path=str(path), suffix=suffix)
            return []

        chunks = _sliding_chunks(text)
        logger.info("document_parsed", path=str(path), chunks=len(chunks))
        return chunks

    except Exception as exc:
        logger.error("document_parse_failed", path=str(path), error=str(exc))
        return []
