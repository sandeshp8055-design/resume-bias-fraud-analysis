"""
Helpers to extract text from uploaded resume files (PDF, DOCX, TXT).
"""
import io
import tempfile
import logging
from typing import Optional

logger = logging.getLogger(__name__)

def extract_text_from_bytes(filename: str, raw_bytes: bytes) -> str:
    """Return extracted text from bytes based on `filename` extension.

    Supports PDF (pdfminer.six), DOCX (python-docx), and plain text.
    Falls back to UTF-8 decode with errors ignored.
    """
    name = (filename or "").lower()

    # PDF
    if name.endswith(".pdf"):
        try:
            from pdfminer.high_level import extract_text
        except Exception as e:
            logger.exception("pdfminer not available: %s", e)
            return ""

        try:
            with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tf:
                tf.write(raw_bytes)
                tf.flush()
                text = extract_text(tf.name)
            return text or ""
        except Exception:
            logger.exception("Failed to extract text from PDF %s", filename)
            return ""

    # DOCX
    if name.endswith(".docx") or name.endswith(".doc"):
        try:
            from docx import Document
        except Exception as e:
            logger.exception("python-docx not available: %s", e)
            return ""

        try:
            doc = Document(io.BytesIO(raw_bytes))
            paragraphs = [p.text for p in doc.paragraphs if p.text]
            return "\n".join(paragraphs)
        except Exception:
            logger.exception("Failed to extract text from DOCX %s", filename)
            return ""

    # Plain text / fallback
    try:
        return raw_bytes.decode("utf-8", errors="ignore")
    except Exception:
        logger.exception("Failed to decode bytes for %s", filename)
        return ""
