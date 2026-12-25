"""Module 1: Legal document extraction, cleaning, segmentation, and pipeline."""

from lexitrace.module1.clean import clean_text, normalize_formatting
from lexitrace.module1.extract import ExtractedBlock, extract_document
from lexitrace.module1.segment import Clause, segment_blocks, segment_text

__all__ = [
    "Clause",
    "ExtractedBlock",
    "clean_text",
    "extract_document",
    "normalize_formatting",
    "process_document",
    "segment_blocks",
    "segment_text",
]


def __getattr__(name: str):
    """Lazily expose process_document so running pipeline via -m triggers no warning."""
    if name == "process_document":
        from lexitrace.module1.pipeline import process_document

        return process_document
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
