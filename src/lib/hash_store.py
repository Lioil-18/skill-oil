# -*- coding: utf-8 -*-
"""
hash_store.py — File hash computation and association storage.

Replaces data/hashes.json with SQLite (src/lib/db.py).
All public API signatures preserved for backward compatibility.
"""

import hashlib
import os
import threading
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent.parent  # video-batch-toolkit/
_LOCK = threading.Lock()  # serializes hash computation (expensive I/O)

# ── Lazy DB init ─────────────────────────────────────────────

def _init_db_if_needed():
    import db
    db.init_db()

# ── Hash Computation (unchanged) ─────────────────────────────

def _hash_file(filepath: str, algo: str) -> str:
    """Compute a single hash (md5 or sha256) for a file."""
    h = hashlib.md5() if algo == 'md5' else hashlib.sha256()
    with open(filepath, 'rb') as f:
        for chunk in iter(lambda: f.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()


def compute_hashes(filepath: str) -> dict:
    """
    Compute MD5 and SHA256 for a file.  Returns {md5, sha256}.
    Raises OSError if the file can't be read.
    """
    if not os.path.isfile(filepath):
        raise FileNotFoundError(filepath)
    return {
        'md5': _hash_file(filepath, 'md5'),
        'sha256': _hash_file(filepath, 'sha256'),
    }


# ── DB-backed Read/Write ─────────────────────────────────────

def _guess_type(filepath: str) -> str:
    ext = os.path.splitext(filepath)[1].lower()
    if ext in ('.mp4', '.mov', '.avi', '.mkv', '.webm', '.flv', '.wmv', '.m4v'):
        return 'video'
    if ext in ('.m4a', '.mp3', '.wav', '.aac', '.flac', '.ogg', '.opus', '.wma'):
        return 'audio'
    if ext in ('.md', '.txt', '.srt', '.vtt', '.ass', '.ssa'):
        return 'text'
    return 'unknown'


def compute_and_store(filepath: str) -> dict:
    """
    Compute hashes and persist to DB.  Returns {md5, sha256, source_type}.
    """
    _init_db_if_needed()
    import db
    h = compute_hashes(filepath)
    fp = str(filepath)
    conn = db.get_db()
    conn.execute(
        """INSERT OR REPLACE INTO files
           (filepath, md5, sha256, source_type, file_size, updated_at)
           VALUES (?,?,?,?,?, datetime('now','localtime'))""",
        (fp, h['md5'], h['sha256'], _guess_type(fp), os.path.getsize(fp))
    )
    conn.commit()
    return h


def compute_and_store_batch(filepaths: list) -> dict:
    """
    Compute and store hashes for multiple files.
    Returns {filepath: {md5, sha256, source_type}, ...}.
    Errors per-file are captured as {error: msg}.
    """
    _init_db_if_needed()
    import db
    result = {}
    for fp in filepaths:
        fp = str(fp)
        try:
            h = compute_hashes(fp)
            conn = db.get_db()
            conn.execute(
                """INSERT OR REPLACE INTO files
                   (filepath, md5, sha256, source_type, file_size, updated_at)
                   VALUES (?,?,?,?,?, datetime('now','localtime'))""",
                (fp, h['md5'], h['sha256'], _guess_type(fp), os.path.getsize(fp))
            )
            conn.commit()
            result[fp] = {'md5': h['md5'], 'sha256': h['sha256'], 'source_type': _guess_type(fp)}
        except Exception as e:
            result[fp] = {'error': str(e)}
    return result


# ── Association (unchanged API, now stored in DB) ────────────

def get_hashes(filepath: str) -> dict:
    """Look up stored hashes + associations for a file path."""
    _init_db_if_needed()
    import db
    row = db.fetch_one(
        'SELECT md5, sha256, source_type, related_audio, related_text, related_source FROM files WHERE filepath=?',
        (str(filepath),)
    )
    if not row:
        return {}
    return {k: row[k] for k in ('md5', 'sha256', 'source_type', 'related_audio', 'related_text', 'related_source') if row[k]}


def get_associations(filepath: str) -> dict:
    """Return related files for the given path."""
    return {k: v for k, v in get_hashes(str(filepath)).items() if k.startswith('related_')}


def associate(source_file: str, related_file: str, relation: str):
    """
    [Backward compatibility] Single-slot association — writes to files.related_* columns.
    Also calls associate_multi() for many-to-many tracking.
    Migrated from v2.x: relation types were 'audio', 'text', 'source'.
    """
    _init_db_if_needed()
    import db
    # Old path: single-value column
    col = {'audio': 'related_audio', 'text': 'related_text', 'source': 'related_source'}.get(relation, 'related_audio')
    conn = db.get_db()
    conn.execute(f'UPDATE files SET {col}=? WHERE filepath=?', (related_file, source_file))
    conn.commit()
    # New path: many-to-many tracking
    try:
        associate_multi(source_file, related_file, relation)
    except Exception:
        pass  # best-effort; old-style column is the primary concern


def associate_multi(source_file: str, related_file: str, relation: str):
    """
    Many-to-many file association (uses file_relations table).
    relation: 'audio' | 'text' | 'source' | 'subtitle' | 'summary' | 'optimized'
    Stores relations in the file_relations table, allowing multiple relations per source file.
    """
    _init_db_if_needed()
    import db
    
    # Ensure both files have MD5
    src_h = get_hashes(source_file)
    if not src_h or not src_h.get('md5'):
        src_h = compute_and_store(source_file)
    src_md5 = src_h.get('md5', '')
    
    rel_h = get_hashes(related_file)
    if not rel_h or not rel_h.get('md5'):
        rel_h = compute_and_store(related_file)
    rel_md5 = rel_h.get('md5', '')
    
    if not src_md5 or not rel_md5:
        return  # cannot link without hashes
    
    conn = db.get_db()
    conn.execute(
        'INSERT OR REPLACE INTO file_relations (source_md5, related_md5, relation_type) VALUES (?,?,?)',
        (src_md5, rel_md5, relation))
    conn.commit()


def get_related_multi(filepath: str, relation: str | None = None) -> list:
    """
    Get all related files for a given file (many-to-many).
    If relation is None, returns all relations.
    Returns list of dicts: [{related_md5, relation_type, filepath}, ...]
    """
    _init_db_if_needed()
    import db
    h = get_hashes(filepath)
    if not h or not h.get('md5'):
        return []
    md5 = h['md5']
    conn = db.get_db()
    if relation:
        rows = conn.execute(
            'SELECT related_md5, relation_type FROM file_relations WHERE source_md5=? AND relation_type=?',
            (md5, relation)).fetchall()
    else:
        rows = conn.execute(
            'SELECT related_md5, relation_type FROM file_relations WHERE source_md5=?',
            (md5,)).fetchall()
    result = []
    for r in rows:
        # Try to resolve filepath from md5
        fp_rows = conn.execute('SELECT filepath FROM files WHERE md5=? LIMIT 1', (r['related_md5'],)).fetchall()
        filepath = fp_rows[0]['filepath'] if fp_rows else None
        result.append({'related_md5': r['related_md5'], 'relation_type': r['relation_type'], 'filepath': filepath})
    return result


def save_text_content(text_path: str, content: str, content_type: str, source_file: str | None = None):
    """
    Save text content (transcript/subtitle/summary/optimized) to DB.
    content_type: 'transcript' | 'subtitle' | 'summary' | 'optimized'
    source_file: the video file this text was derived from
    """
    _init_db_if_needed()
    import db
    h = compute_and_store(text_path)
    if not h or not h.get('md5'):
        return
    md5 = h['md5']
    source_md5 = ''
    if source_file and os.path.isfile(source_file):
        try:
            src_h = get_hashes(source_file)
            if not src_h or not src_h.get('md5'):
                src_h = compute_and_store(source_file)
            source_md5 = src_h.get('md5', '') if src_h else ''
        except Exception:
            pass
    conn = db.get_db()
    conn.execute(
        'INSERT OR REPLACE INTO text_content (md5, text_path, content, content_type, source_md5) VALUES (?,?,?,?,?)',
        (md5, text_path, content, content_type, source_md5))
    conn.commit()


def validate_text_content() -> dict:
    """Check all text_content entries for stale file references.
    Returns {total, stale, valid, stale_entries: [{id, text_path, content_type}]}"""
    _init_db_if_needed()
    import db
    rows = db.fetch_all('SELECT id, text_path, content_type FROM text_content')
    stale = []
    valid = 0
    for r in rows:
        if os.path.isfile(r['text_path']):
            valid += 1
        else:
            stale.append({
                'id': r['id'],
                'text_path': r['text_path'],
                'content_type': r['content_type'],
            })
    return {'total': len(rows), 'valid': valid, 'stale': len(stale), 'stale_entries': stale}


def clean_stale_text_content() -> int:
    """Remove text_content entries whose referenced files no longer exist.
    Returns count of removed rows."""
    _init_db_if_needed()
    import db
    rows = db.fetch_all('SELECT id, text_path FROM text_content')
    removed = 0
    for r in rows:
        if not os.path.isfile(r['text_path']):
            db.execute('DELETE FROM text_content WHERE id=?', (r['id'],))
            removed += 1
    return removed


def flush_stale_relations() -> int:
    """Remove file_relations rows where either MD5 no longer maps to any existing file."""
    _init_db_if_needed()
    import db
    rows = db.fetch_all('SELECT id, source_md5, related_md5 FROM file_relations')
    removed = 0
    for r in rows:
        src_paths = lookup_by_hash(r['source_md5'], 'md5')
        rel_paths = lookup_by_hash(r['related_md5'], 'md5')
        src_alive = any(os.path.isfile(p) for p in src_paths)
        rel_alive = any(os.path.isfile(p) for p in rel_paths)
        if not src_alive or not rel_alive:
            db.execute('DELETE FROM file_relations WHERE id=?', (r['id'],))
            removed += 1
    return removed


def lookup_by_hash(hash_value: str, algo: str = 'md5') -> list:
    """Find all files matching a given hash value."""
    _init_db_if_needed()
    import db
    rows = db.fetch_all(f'SELECT filepath FROM files WHERE {algo}=?', (hash_value,))
    return [r['filepath'] for r in rows]


# ── Helper imports ────────────────────────────────────
import json