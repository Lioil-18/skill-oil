# -*- coding: utf-8 -*-
"""dedup.py - MD5-based processing deduplication engine.

Provides pre_check() / post_store() hooks for expensive processing
endpoints (audio extract, whisper transcribe, subtitle extract).
Files with identical MD5 + processing params reuse cached results."""

import hashlib
import json
import os
import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).parent.parent.parent
_LIB = str(_PROJECT_ROOT / 'src' / 'lib')
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)


def _get_input_md5(filepath: str) -> str:
    """Get or compute MD5 hash for a file. Returns '' if file doesn't exist."""
    if not os.path.isfile(filepath):
        return ''
    from hash_store import get_hashes, compute_and_store
    h = get_hashes(filepath)
    if h and h.get('md5'):
        return h['md5']
    try:
        h = compute_and_store(filepath)
        return h.get('md5', '') if h else ''
    except (FileNotFoundError, OSError):
        return ''


def _params_hash(params: dict | None) -> str:
    """Deterministic short hash of processing parameters."""
    return hashlib.md5(json.dumps(params or {}, sort_keys=True).encode()).hexdigest()[:16]


# -- Public API --------------------------------------------------

def pre_check(filepath: str, task_type: str, params: dict | None = None) -> dict | None:
    """Check dedup cache. Returns dict with cached info or None."""
    md5 = _get_input_md5(filepath)
    if not md5:
        return None
    ph = _params_hash(params)
    from db import fetch_one, execute
    row = fetch_one(
        'SELECT * FROM dedup_cache WHERE source_md5=? AND task_type=? AND params_hash=?',
        (md5, task_type, ph))
    if not row or not row.get('output_path'):
        return None
    output = row['output_path']
    if not os.path.exists(output):
        execute('DELETE FROM dedup_cache WHERE source_md5=? AND task_type=? AND params_hash=?',
                (md5, task_type, ph))
        return None
    return {
        'source_md5': md5,
        'output_path': output,
        'output_md5': row.get('output_md5'),
        'task_type': task_type,
    }


def post_store(source_path: str, task_type: str, output_path: str,
               params: dict | None = None) -> None:
    """Store a successful processing result in dedup cache."""
    md5 = _get_input_md5(source_path)
    if not md5:
        return
    ph = _params_hash(params)
    out_md5 = ''
    if os.path.exists(output_path):
        out_md5 = _get_input_md5(output_path)
    from db import execute
    execute(
        """INSERT OR REPLACE INTO dedup_cache
           (source_md5, task_type, params_hash, output_path, output_md5)
           VALUES (?,?,?,?,?)""",
        (md5, task_type, ph, output_path, out_md5))


def flush_stale() -> int:
    """Remove entries whose source or output files no longer exist.
    Returns count of removed entries."""
    from db import fetch_all, execute
    rows = fetch_all(
        'SELECT source_md5, task_type, params_hash, output_path FROM dedup_cache')
    removed = 0
    for r in rows:
        op = r['output_path']
        if not os.path.exists(op):
            execute(
                'DELETE FROM dedup_cache WHERE source_md5=? AND task_type=? AND params_hash=?',
                (r['source_md5'], r['task_type'], r['params_hash']))
            removed += 1
        # Also clean if source file is gone (cache entry orphaned)
        else:
            h = get_hashes_by_md5(r['source_md5'])
            if h:
                source_path = h[0]
                if not os.path.exists(source_path):
                    execute(
                        'DELETE FROM dedup_cache WHERE source_md5=? AND task_type=? AND params_hash=?',
                        (r['source_md5'], r['task_type'], r['params_hash']))
                    removed += 1
    return removed


def get_hashes_by_md5(md5: str):
    """Look up file paths by MD5 hash."""
    try:
        from db import fetch_all
        rows = fetch_all('SELECT filepath FROM files WHERE md5=?', (md5,))
        return [r['filepath'] for r in rows]
    except Exception:
        return []


def get_stats() -> dict:
    """Return dedup cache statistics."""
    from db import fetch_one, fetch_all
    total = fetch_one('SELECT COUNT(*) AS n FROM dedup_cache')
    rows = fetch_all(
        'SELECT task_type, COUNT(*) AS n FROM dedup_cache GROUP BY task_type')
    return {
        'total': (total or {}).get('n', 0),
        'by_type': {r['task_type']: r['n'] for r in (rows or [])},
    }