# -*- coding: utf-8 -*-
"""
smart_sorter.py — Intelligent Video Sorting

Usage:
    python smart_sorter.py --scan DIR
    python smart_sorter.py --batch files.txt
    python smart_sorter.py --scan DIR --output sort_order.json
    python smart_sorter.py --help

Dependencies: pypinyin (install: pip install pypinyin)
Stdlib only: argparse, os, re, json, subprocess, locale, pathlib
"""

import argparse
import json
import locale
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path


def natural_sort_key(s) -> tuple:
    """Return a 4-tuple sort key: (has_digits, numeric_value, pinyin, raw).
    P2-3: uses pinyin_sort_key for Chinese filenames as fallback when
    locale.strxfrm is not configured for CJK."""
    digits = re.search(r'\d+', os.path.basename(s))
    name = os.path.basename(str(s)).lower()
    if digits:
        return (0, int(digits.group()), pinyin_sort_key(name), name)
    return (1, 0, pinyin_sort_key(name), name)


def pinyin_sort_key(s: str) -> str:
    """Return pinyin romanization of a Chinese string for sorting.
    Falls back to the original string if pypinyin is unavailable."""
    try:
        from pypinyin import lazy_pinyin
        return ' '.join(lazy_pinyin(s))
    except ImportError:
        return s


def get_duration(filepath: str) -> float:
    """Return video duration in seconds using ffprobe, or 0.0 on failure."""
    cmd = [
        'ffprobe', '-v', 'quiet',
        '-print_format', 'json',
        '-show_format', filepath,
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True,
                               encoding='utf-8', timeout=20)
        if result.returncode == 0:
            data = json.loads(result.stdout)
            dur = data.get('format', {}).get('duration')
            return float(dur) if dur else 0.0
    except Exception:
        pass
    return 0.0


def scan_directory(root_dir: str) -> list:
    """Recursively collect all video files from root_dir, sorted by folder
    then by natural filename order."""
    video_exts = {'.mp4', '.avi', '.mov', '.mkv', '.flv', '.wmv'}
    items = []

    root = Path(root_dir)
    # Collect folders first
    folders = sorted(
        [d for d in root.iterdir() if d.is_dir()],
        key=lambda d: pinyin_sort_key(d.name)
    )

    for folder in folders:
        folder_videos = sorted(
            [f for f in folder.iterdir()
             if f.suffix.lower() in video_exts],
            key=natural_sort_key
        )
        for f in folder_videos:
            items.append({
                'path': str(f.resolve()),
                'filename': f.name,
                'folder': folder.name,
                'seq_num': _extract_seq(f.name),
            })

    # Also collect root-level videos (no subfolder)
    root_videos = sorted(
        [f for f in root.iterdir()
         if f.is_file() and f.suffix.lower() in video_exts
         and not any(f.parent == folder for folder in root.glob('*/'))],
        key=natural_sort_key
    )
    for f in root_videos:
        items.append({
            'path': str(f.resolve()),
            'filename': f.name,
            'folder': '',
            'seq_num': _extract_seq(f.name),
        })

    return items


def read_batch(filepath: str) -> list:
    """Read one file path per line from filepath; skip blank/comment lines."""
    items = []
    with open(filepath, 'r', encoding='utf-8') as f:
        for line in f:
            stripped = line.strip()
            if stripped and not stripped.startswith('#'):
                p = Path(stripped)
                if p.suffix.lower() in {'.mp4', '.avi', '.mov', '.mkv', '.flv', '.wmv'}:
                    items.append({
                        'path': str(p.resolve()),
                        'filename': p.name,
                        'folder': p.parent.name,
                        'seq_num': _extract_seq(p.name),
                    })
    return items


def _extract_seq(filename: str) -> int:
    """Extract the first integer sequence from filename, or 0 if none."""
    m = re.search(r'\d+', Path(filename).stem)
    return int(m.group()) if m else 0


def enrich_with_duration(items: list, workers: int = 4) -> list:
    """Add 'duration' field to each item.
    P2-2: uses ThreadPoolExecutor for concurrent ffprobe calls."""
    from concurrent.futures import ThreadPoolExecutor, as_completed

    def _fetch(idx_item):
        idx, item = idx_item
        return idx, get_duration(item['path'])

    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {executor.submit(_fetch, (i, item)): i for i, item in enumerate(items)}
        for future in as_completed(futures):
            idx = futures[future]
            try:
                _, dur = future.result()
                items[idx]['duration'] = round(dur, 1)
            except Exception:
                items[idx]['duration'] = 0.0
    return items


def main():
    parser = argparse.ArgumentParser(
        description='smart_sorter — Intelligent video file sorter',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument('--scan', metavar='DIR',
                        help='scan directory recursively')
    parser.add_argument('--batch', metavar='FILE',
                        help='batch mode: one file path per line')
    parser.add_argument('--output', '-o', metavar='FILE',
                        help='write sort_order.json to file')
    args = parser.parse_args()

    if not args.scan and not args.batch:
        parser.print_help()
        sys.exit(2)

    if args.scan:
        items = scan_directory(args.scan)
    elif args.batch:
        items = read_batch(args.batch)

    if not items:
        print('[ERROR] No video files found', file=sys.stderr)
        sys.exit(2)

    # Enrich with duration (may be slow; log progress)
    print(f'[INFO] Fetching duration for {len(items)} files...', file=sys.stderr)
    items = enrich_with_duration(items)

    result = {'total': len(items), 'items': items}
    json_str = json.dumps(result, ensure_ascii=False, indent=2)

    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            f.write(json_str + '\n')
        print(f'[OK] sort_order.json written: {args.output}')
    else:
        print(json_str)


if __name__ == '__main__':
    main()
