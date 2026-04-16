#!/usr/bin/env python3
"""
Dump all videos from a YouTube channel:
  - Step 1: List video IDs (cached)
  - Step 2: Fetch full metadata per video (resumable, parallel)
  - Step 3: Download video+thumbnails+subtitles as MKV (resumable, sequential)

Each video gets its own subdirectory:
  <output_dir>/<date> - <title> [<id>]/
    ├── video.mkv
    ├── metadata.json
    ├── video.jpg          (thumbnail)
    └── video.en.vtt       (subtitles, if available)

Usage:
  python main.py <channel_url> [options]

See `python main.py --help` for the full list of options, grouped by
pipeline / data / cache / authentication.
"""

import sys
import json
import subprocess
import argparse
import hashlib
import re
import time
from pathlib import Path
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed


# ─── helpers ──────────────────────────────────────────────────────────────────

def _format_date(raw):
    if raw and len(raw) == 8:
        try:
            return datetime.strptime(raw, "%Y%m%d").strftime("%Y-%m-%d")
        except ValueError:
            pass
    return raw

def _format_duration(seconds):
    if seconds is None:
        return None
    seconds = int(seconds)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"

def _extract_thumbnails(thumbnails):
    result = [
        {"url": t["url"], "width": t.get("width"), "height": t.get("height")}
        for t in thumbnails if t.get("url")
    ]
    result.sort(key=lambda x: (x.get("width") or 0, x.get("height") or 0), reverse=True)
    return result

def _normalize(e):
    return {
        "id":            e.get("id"),
        "title":         e.get("title"),
        "url":           f"https://www.youtube.com/watch?v={e.get('id')}",
        "description":   e.get("description"),
        "upload_date":   _format_date(e.get("upload_date")),
        "duration_sec":  e.get("duration"),
        "duration_str":  _format_duration(e.get("duration")),
        "view_count":    e.get("view_count"),
        "like_count":    e.get("like_count"),
        "comment_count": e.get("comment_count"),
        "channel":       e.get("uploader"),
        "channel_id":    e.get("channel_id"),
        "channel_url":   e.get("channel_url"),
        "tags":          e.get("tags", []),
        "categories":    e.get("categories", []),
        "thumbnails":    _extract_thumbnails(e.get("thumbnails", [])),
        "thumbnail":     e.get("thumbnail"),
        "age_limit":     e.get("age_limit"),
        "live_status":   e.get("live_status"),
        "availability":  e.get("availability"),
        "chapters":      e.get("chapters"),
        "subtitles":     list(e.get("subtitles", {}).keys()),
        "language":      e.get("language"),
    }

def _sanitize_filename(name):
    """Remove or replace characters that are problematic in file paths."""
    for ch in '<>:"/\\|?*':
        name = name.replace(ch, '_')
    return name.strip('. ') or 'untitled'

def _video_dir_name(video_id, title=None, upload_date=None):
    """Build the directory name: '<date> - <title> [<id>]'."""
    date_str = upload_date or 'unknown-date'
    title_str = _sanitize_filename(title or 'untitled')
    if len(title_str) > 150:
        title_str = title_str[:150].rstrip()
    return f"{date_str} - {title_str} [{video_id}]"

def _build_video_dir_index(base_dir):
    """Build a mapping of video_id -> directory path from existing directories."""
    index = {}
    if not base_dir.exists():
        return index
    pat = re.compile(r'\[([^\]]+)\]$')
    for entry in base_dir.iterdir():
        if entry.is_dir():
            m = pat.search(entry.name)
            if m:
                index[m.group(1)] = entry
    return index

def _channel_name_from_url(url):
    """Extract a usable channel name from a YouTube URL."""
    for prefix in ('/@', '/c/', '/channel/', '/user/'):
        if prefix in url:
            return url.split(prefix)[1].strip('/')
    return hashlib.md5(url.encode()).hexdigest()[:10]


# ─── step 1: list ─────────────────────────────────────────────────────────────

def list_video_ids(channel_url, cookie_args=()):
    cmd = ["yt-dlp", "--flat-playlist", "--print", "%(id)s", "--no-warnings"]
    cmd += cookie_args
    cmd.append(channel_url)
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        print("Error: timed out listing channel videos.", file=sys.stderr)
        sys.exit(1)
    if result.returncode != 0:
        print(f"Error listing channel:\n{result.stderr}", file=sys.stderr)
        sys.exit(1)
    return [l.strip() for l in result.stdout.strip().splitlines() if l.strip()]


# ─── step 2: metadata ─────────────────────────────────────────────────────────

def fetch_one_meta(video_id, output_dir, dir_index, cookie_args=(), retries=3):
    url = f"https://www.youtube.com/watch?v={video_id}"
    for attempt in range(1, retries + 1):
        cmd = ["yt-dlp", "--skip-download", "--print-json", "--no-warnings", "--no-playlist"]
        cmd += cookie_args
        cmd.append(url)
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired:
            if attempt < retries:
                time.sleep(2 ** attempt)
            continue
        for line in result.stdout.strip().splitlines():
            try:
                data = _normalize(json.loads(line))
                dir_name = _video_dir_name(video_id, data.get("title"), data.get("upload_date"))
                video_dir = output_dir / dir_name
                video_dir.mkdir(parents=True, exist_ok=True)
                meta_file = video_dir / "metadata.json"
                meta_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
                dir_index[video_id] = video_dir
                return data
            except (json.JSONDecodeError, OSError):
                continue
        if attempt < retries:
            time.sleep(2 ** attempt)

    return {"id": video_id, "_error": "fetch_failed"}


def fetch_all_meta(video_ids, output_dir, dir_index, workers, no_resume, cookie_args=(), step_label="Step 2/3"):
    already_done = sum(
        1 for vid in video_ids
        if vid in dir_index and (dir_index[vid] / "metadata.json").exists()
    )
    todo = video_ids if no_resume else [
        vid for vid in video_ids
        if vid not in dir_index or not (dir_index[vid] / "metadata.json").exists()
    ]

    print(f"\n── {step_label}: Metadata ──────────────────────────────")
    print(f"  Cached  : {already_done}  |  To fetch: {len(todo)}")

    if not todo:
        print("  All metadata already cached, skipping.")
        return

    completed = len(video_ids) - len(todo)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(fetch_one_meta, vid, output_dir, dir_index, cookie_args): vid for vid in todo}
        try:
            for future in as_completed(futures):
                vid = futures[future]
                try:
                    data = future.result()
                    completed += 1
                    ok = not (data or {}).get("_error")
                    tag = "OK " if ok else "ERR"
                    title = (data or {}).get("title", vid)[:60] if data else vid
                    print(f"  [{tag}] {completed}/{len(video_ids)}  {title}")
                except Exception as exc:
                    print(f"  [EXC] {vid}: {exc}")
        except KeyboardInterrupt:
            print("\n  Interrupted! Progress saved. Re-run to resume.")
            pool.shutdown(wait=False, cancel_futures=True)
            sys.exit(0)


def fetch_one_comments(video_id, dir_index, cookie_args=(), retries=3):
    video_dir = dir_index.get(video_id)
    if not video_dir:
        return False
    comments_file = video_dir / "video.comments.json"
    url = f"https://www.youtube.com/watch?v={video_id}"
    for attempt in range(1, retries + 1):
        cmd = [
            "yt-dlp", "--skip-download", "--print-json",
            "--write-comments", "--no-write-info-json",
            "--extractor-args", "youtube:max_comments=all,all,all,all",
            "--no-warnings", "--no-playlist",
        ]
        cmd += list(cookie_args)
        cmd.append(url)
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
        except subprocess.TimeoutExpired:
            if attempt < retries:
                time.sleep(2 ** attempt)
            continue
        for line in result.stdout.strip().splitlines():
            try:
                data = json.loads(line)
                comments = data.get("comments") or []
                if comments:
                    comments_file.write_text(
                        json.dumps(comments, ensure_ascii=False, indent=2),
                        encoding="utf-8",
                    )
                    return True
            except (json.JSONDecodeError, OSError):
                continue
        if attempt < retries:
            time.sleep(2 ** attempt)
    return False


def fetch_all_comments(video_ids, dir_index, workers, no_resume, cookie_args=(), step_label="Comments"):
    already_done = sum(
        1 for vid in video_ids
        if vid in dir_index and (dir_index[vid] / "video.comments.json").exists()
    )
    todo = video_ids if no_resume else [
        vid for vid in video_ids
        if vid not in dir_index or not (dir_index[vid] / "video.comments.json").exists()
    ]

    print(f"\n── {step_label}: Comments ──────────────────────────")
    print(f"  Cached  : {already_done}  |  To fetch: {len(todo)}")

    if not todo:
        print("  All comments already cached, skipping.")
        return

    completed = len(video_ids) - len(todo)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(fetch_one_comments, vid, dir_index, cookie_args): vid for vid in todo}
        try:
            for future in as_completed(futures):
                vid = futures[future]
                try:
                    ok = future.result()
                    completed += 1
                    tag = "OK " if ok else "ERR"
                    print(f"  [{tag}] {completed}/{len(video_ids)}  {vid}")
                except Exception as exc:
                    print(f"  [EXC] {vid}: {exc}")
        except KeyboardInterrupt:
            print("\n  Interrupted! Progress saved. Re-run to resume.")
            pool.shutdown(wait=False, cancel_futures=True)
            sys.exit(0)


def merge_metadata(video_ids, dir_index, output_file):
    videos, errors = [], []
    for vid in video_ids:
        video_dir = dir_index.get(vid)
        if not video_dir:
            errors.append(vid)
            continue
        meta_file = video_dir / "metadata.json"
        if not meta_file.exists():
            errors.append(vid)
            continue
        try:
            data = json.loads(meta_file.read_text(encoding="utf-8"))
            if data.get("_error"):
                errors.append(vid)
            else:
                videos.append(data)
        except (json.JSONDecodeError, OSError):
            errors.append(vid)

    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(videos, f, ensure_ascii=False, indent=2)
    return videos, errors


# ─── step 3: download ─────────────────────────────────────────────────────────

def video_is_downloaded(video_dir):
    """Check if a completed MKV exists in this video's directory."""
    if not video_dir or not video_dir.exists():
        return False
    mkvs = list(video_dir.glob("*.mkv"))
    return bool(mkvs) and all(f.stat().st_size > 0 for f in mkvs)

def download_one_video(video_id, video_dir, index, total, auto_subs=None, cookie_args=()):
    """Download video + thumbnail + subtitles into the video directory."""
    if video_is_downloaded(video_dir):
        print(f"  [SKIP] {index}/{total}  {video_id}")
        return True

    url = f"https://www.youtube.com/watch?v={video_id}"
    out_tmpl = str(video_dir / "video.%(ext)s")

    cmd = [
        "yt-dlp",
        "--format", "bestvideo+bestaudio/best",
        "--merge-output-format", "mkv",
        "--continue",
        "--no-part",
        "--retries", "10",
        "--fragment-retries", "10",
        "--retry-sleep", "5",
        "--no-warnings",
        # Thumbnail
        "--write-thumbnail",
        "--convert-thumbnails", "jpg",
        # Subtitles: embed into MKV
        "--embed-subs",
    ]
    cmd += cookie_args
    if auto_subs:
        cmd += ["--write-auto-subs", "--sub-langs", f"{auto_subs},-live_chat"]
    else:
        cmd += ["--sub-langs", "all,-live_chat"]
    cmd += [
        "--ppa", "EmbedSubtitle+ffmpeg_o:-disposition:s 0 -default_mode infer_no_subs",
        # Output
        "--output", out_tmpl,
        url,
    ]

    print(f"  [DL ] {index}/{total}  {video_id}")
    result = subprocess.run(cmd, capture_output=False)
    if result.returncode != 0:
        print(f"  [ERR] Failed: {video_id}")
        return False

    # Download live chat as separate file (best-effort)
    chat_file = video_dir / "video.live_chat.json"
    if not chat_file.exists():
        chat_cmd = [
            "yt-dlp", "--skip-download",
            "--write-subs", "--sub-langs", "live_chat",
            "--no-warnings",
            "--output", str(video_dir / "video.%(ext)s"),
        ] + list(cookie_args) + [url]
        try:
            subprocess.run(chat_cmd, capture_output=True, timeout=120)
        except subprocess.TimeoutExpired:
            pass

    return True


def download_all_videos(video_ids, dir_index, no_resume, auto_subs=None, cookie_args=(), step_label="Step 3/3"):
    print(f"\n── {step_label}: Download ──────────────────────────────")

    already = sum(1 for vid in video_ids if video_is_downloaded(dir_index.get(vid)))
    todo = video_ids if no_resume else [
        vid for vid in video_ids if not video_is_downloaded(dir_index.get(vid))
    ]

    print(f"  Downloaded : {already}  |  Remaining: {len(todo)}")

    failed = []
    for i, vid in enumerate(video_ids, 1):
        video_dir = dir_index.get(vid)
        if not video_dir:
            print(f"  [SKIP] {i}/{len(video_ids)}  {vid} (no metadata)")
            continue
        if video_is_downloaded(video_dir) and not no_resume:
            print(f"  [SKIP] {i}/{len(video_ids)}  {vid}")
            continue
        try:
            ok = download_one_video(vid, video_dir, i, len(video_ids), auto_subs, cookie_args)
            if not ok:
                failed.append(vid)
        except KeyboardInterrupt:
            print("\n  Interrupted! Re-run to resume from here.")
            sys.exit(0)

    return failed


# ─── main ─────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Download YouTube channel: metadata + videos (resumable).")
    parser.add_argument("channel_url")
    parser.add_argument("--output-dir", default=None, metavar="DIR",
                        help="Output directory (default: dump/<channel>)")
    parser.add_argument("--limit", type=int, default=None, metavar="N",
                        help="Only process the N most recent videos")
    parser.add_argument("--workers", type=int, default=4, metavar="N",
                        help="Parallel fetches for metadata and comments (default: 4)")

    pipeline = parser.add_argument_group("pipeline", "select which steps to run (default: all)")
    pipeline_excl = pipeline.add_mutually_exclusive_group()
    pipeline_excl.add_argument("--metadata-only", action="store_true",
                               help="Run list + metadata (+ comments if --comments); skip video downloads")
    pipeline_excl.add_argument("--download-only", action="store_true",
                               help="Run list + video downloads; skip metadata and comments")

    data = parser.add_argument_group("data", "what to collect per video")
    data.add_argument("--comments", action="store_true",
                      help="Fetch all comments+replies into video.comments.json (slow, opt-in)")
    data.add_argument("--auto-subs", default=None, metavar="LANGS",
                      help="Download auto-generated subs for these languages (e.g. 'es,en' or 'all')")

    cache = parser.add_argument_group("cache", "control re-fetching of existing data")
    cache.add_argument("--refresh", action="store_true",
                       help="Re-fetch metadata + comments (mutable data that changes over time)")
    cache.add_argument("--redownload-videos", action="store_true",
                       help="Re-download MKV video files even if present (use for corrupted downloads)")

    auth = parser.add_argument_group("authentication", "pass cookies to yt-dlp for age-gated or private videos")
    auth.add_argument("--cookies-from-browser", default=None, metavar="BROWSER",
                      help="Browser to extract cookies from (e.g. 'firefox', 'chrome')")
    auth.add_argument("--cookies-file", default=None, metavar="FILE",
                      help="Netscape cookie file")

    args = parser.parse_args()

    cookie_args = []
    if args.cookies_from_browser:
        cookie_args = ["--cookies-from-browser", args.cookies_from_browser]
    elif args.cookies_file:
        cookie_args = ["--cookies", args.cookies_file]

    total_steps = 3 + (1 if args.comments and not args.download_only else 0)
    step = 0

    channel_name = _channel_name_from_url(args.channel_url)
    output_dir = Path(args.output_dir) if args.output_dir else Path("dump") / channel_name
    output_dir.mkdir(parents=True, exist_ok=True)
    ids_file = output_dir / "_video_ids.json"
    channel_json = output_dir / "channel.json"

    print(f"Channel    : {args.channel_url}")
    print(f"Output dir : {output_dir}")

    # ── Step 1: list videos ──
    step += 1
    print(f"\n── Step {step}/{total_steps}: Video list ────────────────────────────")
    print(f"  Fetching video list...")
    video_ids = list_video_ids(args.channel_url, cookie_args)
    if ids_file.exists():
        cached = json.loads(ids_file.read_text())
        new_ids = [v for v in video_ids if v not in set(cached)]
        if new_ids:
            print(f"  Found {len(new_ids)} new video(s) since last run.")
    ids_file.write_text(json.dumps(video_ids), encoding="utf-8")
    print(f"  Found {len(video_ids)} videos total.")

    if args.limit:
        video_ids = video_ids[:args.limit]
        print(f"  Limiting to {len(video_ids)} most recent video(s).")

    # Build index of existing video directories
    dir_index = _build_video_dir_index(output_dir)

    if args.download_only and (args.comments or args.refresh):
        ignored = ", ".join(f for f, v in [("--comments", args.comments), ("--refresh", args.refresh)] if v)
        print(f"\n  [WARN] {ignored} ignored with --download-only")

    # ── Step 2: metadata ──
    if not args.download_only:
        step += 1
        fetch_all_meta(video_ids, output_dir, dir_index, args.workers, args.refresh, cookie_args,
                       step_label=f"Step {step}/{total_steps}")
        print(f"\n  Merging metadata → {channel_json}")
        videos, errors = merge_metadata(video_ids, dir_index, channel_json)
        print(f"  Saved {len(videos)} videos. Errors: {len(errors)}")

    # ── Step 3: comments (optional) ──
    if args.comments and not args.download_only:
        step += 1
        fetch_all_comments(video_ids, dir_index, args.workers, args.refresh, cookie_args,
                           step_label=f"Step {step}/{total_steps}")

    # ── Step 4: download ──
    if not args.metadata_only:
        step += 1
        failed = download_all_videos(video_ids, dir_index, args.redownload_videos, args.auto_subs, cookie_args,
                                     step_label=f"Step {step}/{total_steps}")
        if failed:
            print(f"\n  {len(failed)} downloads failed: {', '.join(failed[:10])}")
            print(f"  Re-run to retry.")

    print(f"\n✓ Done.")


if __name__ == "__main__":
    main()
