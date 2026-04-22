#!/usr/bin/env python3
"""
Sample a small demo CSV out of a larger video-caption CSV so the open-source
viewer has something lightweight to auto-load.

Input  CSV columns (required): filename, video_url, video_path, duration, caption_result
Output CSV keeps the same columns, limited to N rows and (optionally) rewrites
`video_url` to point at bundled clips in `videos/`.

Usage:
  python scripts/make_demo_csv.py \
      --src "/Users/you/.../video_action_caption_AAAGames_merged.csv" \
      --dst data/demo.csv \
      --n 10

Options:
  --skip-empty-caption   drop rows whose caption_result does not parse as JSON
  --rewrite-urls-from    e.g. `videos/` — rewrites every video_url to
                         `<prefix><filename>.mp4` so the viewer plays local
                         files that you copy into that folder.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path

EXPECTED_COLS = ["filename", "video_url", "video_path", "duration", "caption_result"]


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--src", required=True, help="Path to source CSV.")
    p.add_argument("--dst", default="data/demo.csv", help="Output CSV path (default: data/demo.csv).")
    p.add_argument("--n", type=int, default=10, help="Number of rows to include (default: 10).")
    p.add_argument("--skip-empty-caption", action="store_true",
                   help="Drop rows whose caption_result cannot be parsed as JSON.")
    p.add_argument("--rewrite-urls-from", default=None,
                   help="Rewrite every video_url to `<prefix><filename>.mp4` (e.g. 'videos/').")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    src = Path(args.src).expanduser()
    dst = Path(args.dst).expanduser()
    if not src.exists():
        print(f"[error] source not found: {src}", file=sys.stderr)
        return 2

    dst.parent.mkdir(parents=True, exist_ok=True)

    csv.field_size_limit(sys.maxsize)
    kept, scanned = 0, 0
    with src.open("r", newline="", encoding="utf-8") as fin, \
         dst.open("w", newline="", encoding="utf-8") as fout:
        reader = csv.DictReader(fin)
        fields = reader.fieldnames or []
        missing = [c for c in EXPECTED_COLS if c not in fields]
        if missing:
            print(f"[error] source CSV is missing columns: {missing}", file=sys.stderr)
            return 2
        writer = csv.DictWriter(fout, fieldnames=EXPECTED_COLS)
        writer.writeheader()
        for row in reader:
            scanned += 1
            if args.skip_empty_caption:
                try:
                    obj = json.loads(row.get("caption_result", ""))
                    if isinstance(obj, list):
                        obj = obj[0] if obj else None
                    if not obj or not (obj.get("global_caption") or obj.get("segments")):
                        continue
                except Exception:
                    continue
            if args.rewrite_urls_from is not None:
                base = args.rewrite_urls_from.rstrip("/")
                row["video_url"] = f"{base}/{row['filename']}.mp4"
            writer.writerow({k: row.get(k, "") for k in EXPECTED_COLS})
            kept += 1
            if kept >= args.n:
                break

    print(f"[ok] scanned {scanned} rows, kept {kept} → {dst}")
    if args.rewrite_urls_from:
        print(f"[hint] remember to place the matching .mp4 clips into {args.rewrite_urls_from}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
