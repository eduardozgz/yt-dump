#!/usr/bin/env python3
"""Scan dump/ for corrupted MKV files by fully decoding them with ffmpeg."""

import argparse
import shutil
import subprocess
import sys
from pathlib import Path


def verify(dump_dir):
    mkvs = sorted(dump_dir.rglob("*.mkv"))
    if not mkvs:
        print(f"No MKV files found in {dump_dir}")
        return

    print(f"Verifying {len(mkvs)} video(s) in {dump_dir}\n")

    corrupted = []
    for i, mkv in enumerate(mkvs, 1):
        label = f"{mkv.parent.name}/{mkv.name}"
        print(f"  [{i}/{len(mkvs)}] {label} ... ", end="", flush=True)

        result = subprocess.run(
            ["ffmpeg", "-hwaccel", "auto", "-v", "error", "-i", str(mkv), "-f", "null", "-"],
            capture_output=True, text=True,
        )

        if result.returncode != 0 or result.stderr.strip():
            print("CORRUPT")
            corrupted.append((mkv, result.stderr.strip()))
        else:
            print("OK")

    print()
    if corrupted:
        print(f"{len(corrupted)} corrupted file(s):")
        for mkv, err in corrupted:
            print(f"\n  {mkv.parent.name}/{mkv.name}")
            for line in err.splitlines()[:5]:
                print(f"    {line}")
    else:
        print("All files OK.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Verify MKV files by fully decoding them with ffmpeg.")
    parser.add_argument("dump_dir", nargs="?", default="dump", help="Directory to scan (default: dump)")
    args = parser.parse_args()

    if not shutil.which("ffmpeg"):
        print("Error: ffmpeg not found in PATH", file=sys.stderr)
        sys.exit(1)

    dump_dir = Path(args.dump_dir)
    if not dump_dir.is_dir():
        print(f"Error: {dump_dir} is not a directory", file=sys.stderr)
        sys.exit(1)

    verify(dump_dir)
