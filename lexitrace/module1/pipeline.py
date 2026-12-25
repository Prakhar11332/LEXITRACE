"""End-to-end Module 1 pipeline and command-line interface."""

import argparse
from pathlib import Path
import sys

from lexitrace.module1.extract import extract_document
from lexitrace.module1.segment import Clause, segment_blocks


def process_document(path: str | Path) -> list[Clause]:
    """Extract, segment, and clean a PDF or DOCX legal document into clauses."""
    blocks = extract_document(path)
    return segment_blocks(blocks)


def _format_clause(clause: Clause) -> str:
    """Format a Clause object into a readable multi-line block for terminal output."""
    header = f"[{clause.id}] (Page {clause.page})"
    if clause.heading:
        header = f"{header} {clause.heading}"
    lines = [
        header,
        f"  Text : {clause.text}",
        f"  Clean: {clause.clean_text}",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Parse CLI arguments, run the pipeline, and print extracted clauses."""
    parser = argparse.ArgumentParser(
        description="LexiTrace Module 1: Extract and segment legal document clauses."
    )
    parser.add_argument(
        "path",
        help="Path to a legal document (.pdf or .docx)",
    )
    args = parser.parse_args(argv)

    clauses = process_document(args.path)
    print(f"Processed '{args.path}' -> {len(clauses)} clauses\n")
    for clause in clauses:
        print(_format_clause(clause))
        print("-" * 60)
    return 0


if __name__ == "__main__":
    sys.exit(main())
