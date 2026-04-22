#!/usr/bin/env python3
"""
Upload local mp4 clips to a GitHub Release and rewrite the demo CSV to point
at the resulting release-asset URLs.

Why GitHub Releases?
  * Free, no extra service to set up (lives in the same repo as GitHub Pages).
  * Up to 2 GB per asset, ~10 GB total per release.
  * Served over HTTPS via a permanent URL of the form
    `https://github.com/<owner>/<repo>/releases/download/<tag>/<name>`.
    That URL 302-redirects to an S3 download URL, which is fine for a plain
    `<video src="...">` — no CORS preflight required.

Prereq:
  * `gh` CLI installed and `gh auth login` done.
  * A GitHub repo you can push to (can be public or private, but for a public
    demo page make sure it's public so the asset URLs are reachable).

Workflow:
  1. Read source CSV (columns: filename, video_url, video_path, duration,
     caption_result).
  2. Keep the first N rows whose mp4 is actually available locally in
     `--videos-dir` (file name = `<filename>.mp4` by default).
  3. Create the release (if it doesn't exist) and upload every matched mp4
     with `gh release upload --clobber`.
  4. Rewrite each row's `video_url` to the public release-asset URL.
  5. Write the rewritten CSV to `--dst-csv` (default: data/demo.csv).

Examples:
  # dry-run to verify everything is wired up
  python scripts/upload_to_github_release.py \\
      --src-csv "/Users/you/.../video_action_caption_AAAGames_merged.csv" \\
      --videos-dir "/Users/you/.../mp4s" \\
      --repo    jiangenhua/video-caption-demo \\
      --tag     demo-assets-v1 \\
      --n 10 \\
      --dry-run

  # real upload
  python scripts/upload_to_github_release.py \\
      --src-csv "/Users/you/.../video_action_caption_AAAGames_merged.csv" \\
      --videos-dir "/Users/you/.../mp4s" \\
      --repo    jiangenhua/video-caption-demo \\
      --tag     demo-assets-v1 \\
      --n 10
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Iterable

EXPECTED_COLS = ["filename", "video_url", "video_path", "duration", "caption_result"]
RELEASE_URL_FMT = "https://github.com/{repo}/releases/download/{tag}/{name}"


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--src-csv", required=True, help="Source CSV (full/large one).")
    p.add_argument("--videos-dir", default="videos",
                   help="Local folder containing the mp4 files "
                        "(default: ./videos).")
    p.add_argument("--repo", default=None,
                   help="GitHub repo in 'owner/name' form. Required unless "
                        "--list-needed is used.")
    p.add_argument("--list-needed", action="store_true",
                   help="Only print the first N rows' expected mp4 filenames "
                        "and whether they exist under --videos-dir, then exit.")
    p.add_argument("--tag", default="demo-assets-v1",
                   help="Release tag to create / reuse (default: demo-assets-v1).")
    p.add_argument("--release-title", default=None,
                   help="Release title (defaults to the tag).")
    p.add_argument("--release-notes", default="Video assets for the open-source caption demo.",
                   help="Release notes body (if the release is created by this script).")
    p.add_argument("--dst-csv", default="data/demo.csv",
                   help="Output CSV path (default: data/demo.csv).")
    p.add_argument("--n", type=int, default=10,
                   help="Max rows to include in the demo CSV (default: 10).")
    p.add_argument("--skip-empty-caption", action="store_true",
                   help="Drop rows whose caption_result doesn't parse as JSON.")
    p.add_argument("--file-pattern", default="{filename}.mp4",
                   help="How to derive the local file name from a row "
                        "(default: '{filename}.mp4').")
    p.add_argument("--asset-pattern", default="{filename}.mp4",
                   help="How to name the uploaded asset in the release "
                        "(default: '{filename}.mp4').")
    p.add_argument("--dry-run", action="store_true",
                   help="Print what would be uploaded without touching GitHub "
                        "or writing the destination CSV.")
    p.add_argument("--overwrite-existing-assets", action="store_true",
                   help="Pass --clobber to 'gh release upload' (default: on).",
                   default=True)
    return p.parse_args()


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def fatal(msg: str, code: int = 2) -> "None":
    log(f"[fatal] {msg}")
    raise SystemExit(code)


def require_gh() -> None:
    if shutil.which("gh") is None:
        fatal("`gh` CLI not found. Install it from https://cli.github.com/ and run `gh auth login`.")
    try:
        subprocess.run(["gh", "auth", "status"], check=True, capture_output=True)
    except subprocess.CalledProcessError as e:
        stderr = (e.stderr or b"").decode(errors="replace").strip()
        fatal(f"`gh` CLI is not authenticated. Run `gh auth login`. Details:\n{stderr}")


def ensure_release(repo: str, tag: str, title: str | None, notes: str, dry_run: bool) -> None:
    r = subprocess.run(
        ["gh", "release", "view", tag, "--repo", repo],
        capture_output=True,
    )
    if r.returncode == 0:
        log(f"[ok] release '{tag}' already exists on {repo}")
        return
    cmd = [
        "gh", "release", "create", tag,
        "--repo", repo,
        "--title", title or tag,
        "--notes", notes,
    ]
    log(f"[do] {'[dry-run] ' if dry_run else ''}creating release '{tag}' on {repo}")
    if dry_run:
        return
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0:
        fatal("failed to create release:\n" + r.stderr.decode(errors="replace"))


def upload_asset(repo: str, tag: str, src: Path, asset_name: str, dry_run: bool) -> None:
    cmd = ["gh", "release", "upload", tag,
           f"{src}#{asset_name}",
           "--repo", repo, "--clobber"]
    log(f"[do] {'[dry-run] ' if dry_run else ''}upload {src.name} -> {asset_name}")
    if dry_run:
        return
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0:
        fatal(f"failed to upload {src}:\n" + r.stderr.decode(errors="replace"))


def caption_ok(raw: str) -> bool:
    try:
        obj = json.loads(raw or "")
    except Exception:
        return False
    if isinstance(obj, list):
        obj = obj[0] if obj else None
    return bool(obj and (obj.get("global_caption") or obj.get("segments")))


def iter_source_rows(src: Path, skip_empty_caption: bool) -> Iterable[dict]:
    csv.field_size_limit(sys.maxsize)
    with src.open("r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        missing = [c for c in EXPECTED_COLS if c not in (reader.fieldnames or [])]
        if missing:
            fatal(f"source CSV is missing columns: {missing}")
        for row in reader:
            if skip_empty_caption and not caption_ok(row.get("caption_result", "")):
                continue
            yield row


def main() -> int:
    args = parse_args()

    src_csv = Path(args.src_csv).expanduser().resolve()
    dst_csv = Path(args.dst_csv).expanduser().resolve()
    videos_dir = Path(args.videos_dir).expanduser().resolve()

    if not src_csv.exists():
        fatal(f"source CSV not found: {src_csv}")
    videos_dir.mkdir(parents=True, exist_ok=True)

    if args.list_needed:
        log(f"[info] first {args.n} rows of {src_csv} — expected local mp4s:")
        log(f"[info] checking against {videos_dir}")
        missing_cnt, ok_cnt = 0, 0
        for i, row in enumerate(iter_source_rows(src_csv, args.skip_empty_caption)):
            if i >= args.n:
                break
            try:
                local_name = args.file_pattern.format(**row)
            except KeyError as e:
                fatal(f"--file-pattern references unknown field {e}")
            exists = (videos_dir / local_name).exists()
            mark = "✓" if exists else "✗"
            if exists: ok_cnt += 1
            else: missing_cnt += 1
            print(f"  {mark}  {local_name}")
        log(f"[info] {ok_cnt} found, {missing_cnt} missing under {videos_dir}")
        return 0

    if not args.repo or not re.match(r"^[\w.-]+/[\w.-]+$", args.repo):
        fatal(f"--repo must be owner/name, got: {args.repo!r}")
    if not any(videos_dir.iterdir()):
        fatal(f"--videos-dir is empty: {videos_dir} "
              "(run with --list-needed to see which mp4s to drop in there)")

    require_gh()

    log(f"[info] scanning {src_csv} and matching files in {videos_dir}")
    picked: list[dict] = []
    missing: list[str] = []
    for row in iter_source_rows(src_csv, args.skip_empty_caption):
        if len(picked) >= args.n:
            break
        try:
            local_name = args.file_pattern.format(**row)
        except KeyError as e:
            fatal(f"--file-pattern references unknown field {e}")
        local_path = videos_dir / local_name
        if not local_path.exists():
            missing.append(local_name)
            continue
        picked.append({**row, "_local_path": str(local_path),
                       "_asset_name": args.asset_pattern.format(**row)})

    log(f"[info] matched {len(picked)} rows; {len(missing)} rows skipped "
        f"(file not found in {videos_dir})")
    if picked:
        log("[info] first matches:")
        for row in picked[:5]:
            log(f"        - {row['filename']}  <-  {row['_local_path']}")
    if missing:
        preview = ", ".join(missing[:5])
        more = "" if len(missing) <= 5 else f"  (+{len(missing)-5} more)"
        log(f"[warn] skipped because file missing: {preview}{more}")
    if not picked:
        fatal("no matching mp4 files found; aborting")

    ensure_release(args.repo, args.tag, args.release_title, args.release_notes, args.dry_run)
    for row in picked:
        upload_asset(args.repo, args.tag, Path(row["_local_path"]),
                     row["_asset_name"], args.dry_run)

    log(f"[info] writing rewritten CSV -> {dst_csv}")
    if args.dry_run:
        log("[dry-run] skipping CSV write")
        log("[dry-run] new URLs would look like:")
        for row in picked[:3]:
            url = RELEASE_URL_FMT.format(repo=args.repo, tag=args.tag, name=row["_asset_name"])
            log(f"          {row['filename']}  ->  {url}")
        return 0

    dst_csv.parent.mkdir(parents=True, exist_ok=True)
    with dst_csv.open("w", newline="", encoding="utf-8") as fout:
        writer = csv.DictWriter(fout, fieldnames=EXPECTED_COLS)
        writer.writeheader()
        for row in picked:
            row["video_url"] = RELEASE_URL_FMT.format(
                repo=args.repo, tag=args.tag, name=row["_asset_name"]
            )
            writer.writerow({k: row.get(k, "") for k in EXPECTED_COLS})

    log(f"[ok] wrote {len(picked)} rows to {dst_csv}")
    log(f"[ok] Pages URL will pick this up automatically on next page load.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
