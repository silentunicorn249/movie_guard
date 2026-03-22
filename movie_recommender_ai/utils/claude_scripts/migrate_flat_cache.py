#!/usr/bin/env python3
"""Migrate flat cache files into the nested movie-folder structure.

Old layouts (pre-restructure commit):
  .cache/llm_calls/{md5_hash}.json
  .cache/scraping/{md5_hash}.json
  .cache/pipeline/{md5_hash}.json

New layouts:
  .cache/llm_calls/{movie-slug}_{imdb_id}/{phase}/{md5_hash}.json
  .cache/scraping/{movie-slug}_{imdb_id}/{source}.json
  .cache/pipeline/{movie-slug}_{imdb_id}.json

Migration notes:
  - LLM flat files embed a "phase" key but no movie metadata →
    placed under an "unknown" movie folder, organised by phase.
  - Scraping flat files use an old schema incompatible with the
    current Scene model → moved to {unknown}/_flat_backup/.
  - Pipeline flat files embed no metadata at all →
    moved to {unknown}/_flat_backup/.
  - Files already in subdirectories are left untouched.

Usage (from movie_recommender_ai/):
    venv/bin/python utils/claude_scripts/migrate_flat_cache.py [--dry-run]
"""

import argparse
import json
import os
import shutil

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LLM_CACHE_DIR = os.path.join(PROJECT_ROOT, ".cache", "llm_calls")
SCRAPING_CACHE_DIR = os.path.join(PROJECT_ROOT, ".cache", "scraping")
PIPELINE_CACHE_DIR = os.path.join(PROJECT_ROOT, ".cache", "pipeline")


def _move(src: str, dest_dir: str, dest_filename: str, dry_run: bool, label: str) -> None:
    dest_path = os.path.join(dest_dir, dest_filename)
    if dry_run:
        print(f"  [DRY RUN] {label}")
    else:
        os.makedirs(dest_dir, exist_ok=True)
        shutil.move(src, dest_path)
        print(f"  MOVED {label}")


def migrate_llm_cache(dry_run: bool = False) -> int:
    """Move flat LLM cache files into unknown/{phase}/ subdirectories."""
    if not os.path.isdir(LLM_CACHE_DIR):
        print("  No LLM cache directory found, nothing to migrate.")
        return 0

    moved = 0
    for filename in os.listdir(LLM_CACHE_DIR):
        filepath = os.path.join(LLM_CACHE_DIR, filename)
        if not (os.path.isfile(filepath) and filename.endswith(".json")):
            continue

        try:
            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            print(f"  SKIP {filename}: failed to read ({e})")
            continue

        phase = data.get("phase") or "unknown"
        dest_dir = os.path.join(LLM_CACHE_DIR, "unknown", phase)
        _move(filepath, dest_dir, filename, dry_run, f"{filename} -> unknown/{phase}/{filename}")
        moved += 1

    return moved


def migrate_scraping_cache(dry_run: bool = False) -> int:
    """Move flat scraping cache files into unknown/_flat_backup/."""
    if not os.path.isdir(SCRAPING_CACHE_DIR):
        print("  No scraping cache directory found, nothing to migrate.")
        return 0

    moved = 0
    for filename in os.listdir(SCRAPING_CACHE_DIR):
        filepath = os.path.join(SCRAPING_CACHE_DIR, filename)
        if not (os.path.isfile(filepath) and filename.endswith(".json")):
            continue

        dest_dir = os.path.join(SCRAPING_CACHE_DIR, "unknown", "_flat_backup")
        _move(filepath, dest_dir, filename, dry_run, f"{filename} -> unknown/_flat_backup/{filename}")
        moved += 1

    return moved


def migrate_pipeline_cache(dry_run: bool = False) -> int:
    """Move flat pipeline cache files (MD5-named) into unknown/_flat_backup/.

    The pipeline cache now uses {movie-slug}_{imdb_id}.json filenames, so any
    purely hex-named file is from the old layout and has no recoverable movie
    metadata.
    """
    if not os.path.isdir(PIPELINE_CACHE_DIR):
        print("  No pipeline cache directory found, nothing to migrate.")
        return 0

    moved = 0
    for filename in os.listdir(PIPELINE_CACHE_DIR):
        filepath = os.path.join(PIPELINE_CACHE_DIR, filename)
        if not (os.path.isfile(filepath) and filename.endswith(".json")):
            continue

        # Only migrate files whose names look like bare MD5 hashes
        # (32 hex chars + .json) — slug-based names contain hyphens/letters.
        stem = filename[:-5]  # strip .json
        if not (len(stem) == 32 and all(c in "0123456789abcdef" for c in stem)):
            continue

        dest_dir = os.path.join(PIPELINE_CACHE_DIR, "unknown", "_flat_backup")
        _move(filepath, dest_dir, filename, dry_run, f"{filename} -> unknown/_flat_backup/{filename}")
        moved += 1

    return moved


def main():
    parser = argparse.ArgumentParser(description="Migrate flat cache files to nested structure")
    parser.add_argument("--dry-run", action="store_true", help="Show what would be done without moving files")
    args = parser.parse_args()

    print(f"{'DRY RUN - ' if args.dry_run else ''}Migrating flat cache files...\n")

    sections = [
        ("LLM Cache",      migrate_llm_cache),
        ("Scraping Cache", migrate_scraping_cache),
        ("Pipeline Cache", migrate_pipeline_cache),
    ]

    total = 0
    for label, fn in sections:
        print(f"=== {label} ===")
        count = fn(dry_run=args.dry_run)
        verb = "would be moved" if args.dry_run else "moved"
        print(f"  {count} file(s) {verb}\n")
        total += count

    if total == 0:
        print("Nothing to migrate.")
    else:
        verb = "would be moved" if args.dry_run else "migrated"
        print(f"Total: {total} file(s) {verb}.")


if __name__ == "__main__":
    main()
