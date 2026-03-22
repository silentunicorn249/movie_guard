"""Run the full pipeline on a movie and display results with source breakdown.

Usage:
    venv/bin/python utils/claude_scripts/run_pipeline_test.py [--title TITLE] [--imdb IMDB_ID]

Defaults to Inception (tt1375666) if no arguments provided.
"""

import argparse
import asyncio
import json
import logging
import sys
import os

# Ensure the project root is on the path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from src.timestamps_pipeline.pipeline import run_pipeline
from src.timestamps_pipeline.models import PipelineRequest


def format_seconds(s: float) -> str:
    """Convert seconds to HH:MM:SS."""
    h = int(s // 3600)
    m = int((s % 3600) // 60)
    sec = int(s % 60)
    return f"{h:02d}:{m:02d}:{sec:02d}"


async def main():
    parser = argparse.ArgumentParser(description="Run pipeline test")
    parser.add_argument("--title", default="Inception", help="Movie title")
    parser.add_argument("--imdb", default="tt1375666", help="IMDb ID")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(name)s %(levelname)s %(message)s",
        datefmt="%H:%M:%S",
    )

    print(f"\n{'='*70}")
    print(f"  Running pipeline: {args.title} ({args.imdb})")
    print(f"{'='*70}\n")

    request = PipelineRequest(movie_title=args.title, imdb_id=args.imdb)
    result = await run_pipeline(request)

    # Display metadata
    print(f"\n{'='*70}")
    print("  PIPELINE METADATA")
    print(f"{'='*70}")
    if result.metadata:
        for key, value in result.metadata.items():
            print(f"  {key}: {value}")

    # Display errors
    if result.errors:
        print(f"\n  Errors ({len(result.errors)}):")
        for err in result.errors:
            print(f"    ⚠ {err}")

    # Display timestamps grouped by category
    print(f"\n{'='*70}")
    print(f"  EXTRACTED TIMESTAMPS ({len(result.timestamps)} total)")
    print(f"{'='*70}")

    gory = [t for t in result.timestamps if t.category.value == "GORY"]
    sexual = [t for t in result.timestamps if t.category.value == "SEXUAL"]

    for label, timestamps in [("GORY", gory), ("SEXUAL", sexual)]:
        if not timestamps:
            continue
        print(f"\n  --- {label} ({len(timestamps)}) ---")
        for t in sorted(timestamps, key=lambda x: x.start):
            spoiler_flag = " [SPOILER]" if t.spoiler else ""
            print(
                f"  [{format_seconds(t.start)} - {format_seconds(t.end)}] "
                f"conf={t.confidence:.2f}{spoiler_flag}"
            )
            # Truncate long descriptions
            desc = t.description[:120] + "..." if len(t.description) > 120 else t.description
            print(f"    {desc}")

    print(f"\n{'='*70}")
    print("  Done.")
    print(f"{'='*70}\n")


if __name__ == "__main__":
    asyncio.run(main())
