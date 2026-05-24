# -*- coding: utf-8 -*-
"""
meta_bindings.py — MD5 ↔ 视频元信息绑定存储

以 MD5 作为全局唯一主键，支持一对多（同一哈希可挂多组元信息）。
持久化：data/vbt.db 的 metadata 表（替代 meta_bindings.json）。

Functions (API 完全兼容原有接口):
    load_bindings()          → 加载全部绑定数据（兼容旧 JSON 格式）
    save_bindings(data)      → 持久化写入（兼容旧 JSON 格式）
    bind_meta(filepath)      → 计算哈希 + 提取元信息 + 写入绑定
    bind_batch(filepaths)    → 批量绑定
    get_by_hash(md5)         → 按 MD5 查所有条目
    get_by_file(filepath)    → 按文件路径查条目 + 同哈希副本数
    unbind(entry_id)         → 按 entry_id 移除单条目
    unbind_file(filepath)    → 按文件路径移除条目
    get_meta(filepath)       → 查单文件的元信息条目
"""
import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

# ── Paths ──────────────────────────────────────────────────────
ROOT = Path(__file__).parent.parent.parent  # video-batch-toolkit/

# ── Lazy DB init ──────────────────────────────────────────────

def _init_db_if_needed():
    import db
    db.init_db()

# ================================================================
#  Load / Save (DB-backed, API-compatible)
# ================================================================

def load_bindings() -> dict:
    """Load from metadata table, return {version, bindings: {md5: {...}}}."""
    _init_db_if_needed()
    import db
    rows = db.fetch_all('SELECT * FROM metadata')
    bindings = {}
    for r in rows:
        md5 = r['md5']
        entry = json.loads(r['extra'] or '{}')
        entry['audio_path'] = r['audio_path']
        entry['text_path'] = r['text_path']
        entry['filepath'] = r['filepath']
        if md5 not in bindings:
            bindings[md5] = {'md5': md5, 'sha256': r.get('sha256', ''), 'entries': []}
        bindings[md5]['entries'].append(entry)
    return {'version': 1, 'bindings': bindings}


def save_bindings(data: dict) -> None:
    """Persist to metadata table (compatible with load_bindings output)."""
    _init_db_if_needed()
    import db
    bindings = data.get('bindings', {})
    for md5, val in bindings.items():
        entries = val.get('entries', [])
        for entry in entries:
            fp = entry.get('file_path', '')
            extra = {k: v for k, v in entry.items()
                     if k not in ('audio_path', 'text_path', 'filepath')}
            db.execute(
                """INSERT INTO metadata
                   (md5, sha256, filepath, audio_path, text_path, extra)
                   VALUES (?,?,?,?,?,?)
                   ON CONFLICT(md5, filepath) DO UPDATE SET
                       sha256 = excluded.sha256,
                       audio_path = excluded.audio_path,
                       text_path = excluded.text_path,
                       extra = excluded.extra""",
                (md5, val.get('sha256', ''), fp, entry.get('audio_path'), entry.get('text_path'), json.dumps(extra))
            )


# ================================================================
#  Core: Bind
# ================================================================

def _extract_meta(filepath: str) -> dict | None:
    """Extract metadata for a video file using ffprobe_reader."""
    try:
        import sys
        lib_dir = str(ROOT / 'src' / 'lib')
        if lib_dir not in sys.path:
            sys.path.insert(0, lib_dir)
        from ffprobe_reader import run_ffprobe, extract_params, _extract_creation_time
        raw = run_ffprobe(filepath)
        params = extract_params(raw)
        created = _extract_creation_time(raw)
        return {
            'codec_name': params.get('codec_name'),
            'width': params.get('width'),
            'height': params.get('height'),
            'fps': params.get('fps', 0.0),
            'duration': params.get('duration', 0.0),
            'file_size': params.get('file_size', 0),
            'has_audio': params.get('has_audio', False),
            'audio_codec': params.get('audio_codec'),
            'sample_rate': params.get('sample_rate', 0),
            'channels': params.get('channels', 0),
            'created_time': created,
        }
    except Exception as e:
        try:
            st = os.stat(filepath)
            return {
                'codec_name': None, 'width': None, 'height': None,
                'fps': 0.0, 'duration': 0.0,
                'file_size': st.st_size,
                'has_audio': False, 'audio_codec': None,
                'sample_rate': 0, 'channels': 0,
                'created_time': None,
                '_extract_error': str(e),
            }
        except Exception:
            return None


def bind_meta(filepath: str) -> dict | None:
    """
    Bind a file's metadata under its MD5 hash.
    Returns the entry dict + md5 used, or None on failure.
    """
    filepath = str(filepath)
    if not os.path.isfile(filepath):
        return None

    # Get hash from existing hash_store
    try:
        import sys
        lib_dir = str(ROOT / 'src' / 'lib')
        if lib_dir not in sys.path:
            sys.path.insert(0, lib_dir)
        from hash_store import compute_and_store, get_hashes
    except ImportError:
        return None

    # Compute + store hash first
    hashes = get_hashes(filepath)
    if not hashes:
        h_result = compute_and_store(filepath)
        hashes = h_result if h_result else {}
    md5 = hashes.get('md5')
    sha256 = hashes.get('sha256', '')
    if not md5:
        return None

    # Extract metadata
    meta = _extract_meta(filepath)
    if meta is None:
        return None

    # Build entry
    entry = {
        'id': uuid.uuid4().hex,
        'added_at': datetime.now(timezone.utc).isoformat(),
        'file_path': filepath,
        'file_name': os.path.basename(filepath),
        'file_size': meta.get('file_size', 0),
        'hash_stored': True,
        'meta': meta,
    }

    # Write into metadata table
    _init_db_if_needed()
    import db
    db.execute(
        """INSERT INTO metadata
           (md5, sha256, filepath, audio_path, text_path, extra)
           VALUES (?,?,?,?,?,?)
           ON CONFLICT(md5, filepath) DO UPDATE SET
               sha256 = excluded.sha256,
               extra = excluded.extra""",
        (md5, sha256, filepath, '', '', json.dumps({'id': entry['id'], **entry}))
    )

    return {'md5': md5, 'entry': entry}


def bind_batch(filepaths: list[str]) -> dict[str, dict]:
    """Batch bind metadata. Returns {filepath: {md5, entry} | None}."""
    results = {}
    for fp in filepaths:
        results[str(fp)] = bind_meta(str(fp))
    return results


# ================================================================
#  Query
# ================================================================

def get_by_hash(md5: str) -> dict | None:
    """Get all entries for a given MD5 hash."""
    _init_db_if_needed()
    import db
    rows = db.fetch_all('SELECT * FROM metadata WHERE md5=?', (md5,))
    if not rows:
        return None
    entries = []
    for r in rows:
        extra = json.loads(r['extra'] or '{}')
        entries.append(extra)
    return {'md5': md5, 'sha256': rows[0].get('sha256', ''), 'entries': entries}


def get_by_file(filepath: str) -> dict | None:
    """Look up a file's binding by finding its MD5 hash first."""
    filepath = str(filepath)
    if not os.path.isfile(filepath):
        return None

    # Look up hash
    try:
        import sys
        lib_dir = str(ROOT / 'src' / 'lib')
        if lib_dir not in sys.path:
            sys.path.insert(0, lib_dir)
        from hash_store import get_hashes
        hashes = get_hashes(filepath)
    except ImportError:
        return None

    md5 = hashes.get('md5')
    if not md5:
        return None

    return get_by_hash(md5)


def unbind_preview(entry_id: str) -> list:
    """Preview what unbind(entry_id) would delete. Returns list of matching rows."""
    _init_db_if_needed()
    import db
    rows = db.fetch_all('SELECT * FROM metadata')
    result = []
    for r in rows:
        extra = json.loads(r['extra'] or '{}')
        if extra.get('id') == entry_id:
            result.append(dict(r))
    return result


def unbind(entry_id: str) -> bool:
    """Remove a binding entry by its UUID (entry['id'])."""
    _init_db_if_needed()
    import db
    rows = db.fetch_all('SELECT * FROM metadata')
    for r in rows:
        extra = json.loads(r['extra'] or '{}')
        if extra.get('id') == entry_id:
            db.execute('DELETE FROM metadata WHERE id=?', (r['id'],))
            return True
    return False


def unbind_file_preview(filepath: str) -> list:
    """Preview what unbind_file(filepath) would delete. Returns list of matching rows."""
    _init_db_if_needed()
    import db
    rows = db.fetch_all('SELECT * FROM metadata WHERE filepath=?', (str(filepath),))
    return [dict(r) for r in rows]


def unbind_file(filepath: str) -> int:
    """Remove all binding entries for a given file path."""
    _init_db_if_needed()
    import db
    result = db.execute('DELETE FROM metadata WHERE filepath=?', (str(filepath),))
    return result.rowcount if result else 0


def get_meta(filepath: str) -> dict | None:
    """Get a single file's metadata entry."""
    result = get_by_file(filepath)
    if result and result.get('entries'):
        return result['entries'][-1]  # most recent
    return None


def flush_stale_metadata() -> int:
    """Remove metadata entries whose filepath no longer exists on disk."""
    _init_db_if_needed()
    import db
    import os as _os
    rows = db.fetch_all('SELECT id, filepath FROM metadata')
    removed = 0
    for r in rows:
        if not _os.path.isfile(r['filepath']):
            db.execute('DELETE FROM metadata WHERE id=?', (r['id'],))
            removed += 1
    return removed