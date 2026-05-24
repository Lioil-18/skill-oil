# -*- coding: utf-8 -*-
"""
db.py — MD5 Unified Database Core
Replaces hashes.json / meta_bindings.json / records.json with single SQLite DB.

Design:
  - WAL mode for concurrent read/write
  - Thread-local connections (reuse within same thread)
  - Lazy init: first call to get_db() runs init_db()
  - One-shot migration: detect .json files → import → rename .bak
  - transaction() context manager for multi-statement atomicity

P2: transaction() wraps multi-step writes, execute() skips auto-commit when
    inside an active transaction to avoid premature commits.
  - User data stored in platform-specific app data directory (not project root)
"""

import json
import os
import shutil
import sqlite3
import sys
import threading
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent.parent  # video-batch-toolkit/


def get_user_data_dir() -> Path:
    """Return platform-appropriate user data directory.

    Windows:  %APPDATA%/VideoBatchToolkit
    macOS:    ~/Library/Application Support/VideoBatchToolkit
    Linux:    ~/.local/share/VideoBatchToolkit

    Overridable via VBT_DATA_DIR environment variable.
    """
    env = os.environ.get('VBT_DATA_DIR')
    if env:
        return Path(env)
    if sys.platform == 'win32':
        base = Path(os.environ.get('APPDATA', str(Path.home() / 'AppData' / 'Roaming')))
    elif sys.platform == 'darwin':
        base = Path.home() / 'Library' / 'Application Support'
    else:
        base = Path(os.environ.get('XDG_DATA_HOME', str(Path.home() / '.local' / 'share')))
    data_dir = base / 'VideoBatchToolkit'
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


# ── Legacy project data dir (for migration) ─────────────────────
LEGACY_DATA_DIR = PROJECT_ROOT / 'data'

# ── Active user data dir ────────────────────────────────────────
USER_DATA_DIR = get_user_data_dir()
DATA_DIR = USER_DATA_DIR / 'data'
DB_PATH = DATA_DIR / 'vbt.db'

_local = threading.local()
_INIT_DONE = threading.Event()


# ── Transaction Support ─────────────────────────────────────────

def _in_transaction() -> bool:
    """Check if the current thread is inside a transaction()."""
    return getattr(_local, 'transaction_depth', 0) > 0


import contextlib

@contextlib.contextmanager
def transaction():
    """Context manager for multi-statement atomic writes.

    Usage:
        with transaction():
            execute('INSERT INTO jobs ...')
            execute('INSERT INTO job_files ...')
        # Auto-commit on success, rollback on exception.

    Inside the block, execute() skips auto-commit so all statements
    live in a single transaction.  On __exit__: commit or rollback.
    """
    depth = getattr(_local, 'transaction_depth', 0)
    _local.transaction_depth = depth + 1
    db = get_db()
    if depth == 0:
        db.execute('BEGIN')
    try:
        yield db
        if depth == 0:
            db.commit()
    except Exception:
        if depth == 0:
            db.rollback()
        raise
    finally:
        _local.transaction_depth = depth


# ── Connection Management ────────────────────────────────────────

def get_db() -> sqlite3.Connection:
    """Thread-local DB connection. Auto-inits on first call."""
    if not _INIT_DONE.is_set():
        init_db()
    conn = getattr(_local, 'conn', None)
    if conn is None:
        conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.row_factory = sqlite3.Row
        _local.conn = conn
    return conn

# ── Helpers ────────────────────────────────────────────────────

def _add_column(conn, table: str, col: str, typ: str):
    """ALTER TABLE IF COLUMN NOT EXISTS (SQLite 3.35+)."""
    try:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")
        conn.commit()
    except sqlite3.OperationalError:
        pass  # column already exists

# ── Schema Init ──────────────────────────────────────────────────

def init_db():
    """Create tables and indexes if they don't exist. Idempotent."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    # Migrate legacy DB from project dir BEFORE we connect (so DB_PATH
    # doesn't exist yet and the migration check isn't tripped).
    _migrate_legacy_db()

    conn = sqlite3.connect(str(DB_PATH))
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS files (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            filepath    TEXT NOT NULL UNIQUE,
            md5         TEXT,
            sha256      TEXT,
            source_type TEXT DEFAULT 'video',
            file_size   INTEGER,
            width       INTEGER,
            height      INTEGER,
            duration    REAL,
            created_at  TEXT DEFAULT (datetime('now','localtime')),
            updated_at  TEXT DEFAULT (datetime('now','localtime'))
        );
        CREATE INDEX IF NOT EXISTS idx_files_md5 ON files(md5);
        CREATE INDEX IF NOT EXISTS idx_files_path ON files(filepath);

        CREATE TABLE IF NOT EXISTS metadata (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            md5          TEXT NOT NULL,
            sha256       TEXT,
            filepath     TEXT NOT NULL,
            audio_path   TEXT,
            text_path    TEXT,
            thumbnail_path TEXT,
            extra        TEXT,
            created_at   TEXT DEFAULT (datetime('now','localtime')),
            UNIQUE(md5, filepath)
        );
        CREATE INDEX IF NOT EXISTS idx_metadata_md5 ON metadata(md5);

        CREATE TABLE IF NOT EXISTS jobs (
            id          TEXT PRIMARY KEY,
            task_type   TEXT NOT NULL,
            status      TEXT DEFAULT 'pending',
            description TEXT,
            mode        TEXT,
            phases      TEXT,
            config      TEXT,
            result      TEXT,
            error       TEXT,
            input_count INTEGER DEFAULT 0,
            extra       TEXT,
            created_at  TEXT DEFAULT (datetime('now','localtime')),
            updated_at  TEXT DEFAULT (datetime('now','localtime'))
        );
        CREATE INDEX IF NOT EXISTS idx_jobs_created ON jobs(created_at DESC);

        CREATE TABLE IF NOT EXISTS job_files (
            id      INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id  TEXT REFERENCES jobs(id) ON DELETE CASCADE,
            role    TEXT DEFAULT 'input',
            filepath TEXT NOT NULL,
            name    TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_jobfiles_job ON job_files(job_id);
        CREATE INDEX IF NOT EXISTS idx_jobfiles_path ON job_files(filepath);
    """)

    # Add columns for backward compatibility (may already exist)
    _add_column(conn, 'files', 'related_audio', 'TEXT')
    _add_column(conn, 'files', 'related_text', 'TEXT')
    _add_column(conn, 'files', 'related_source', 'TEXT')

    # Merge sources table — records which source files went into each merge output
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS merge_sources (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id        TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
            source_path   TEXT NOT NULL,
            source_md5    TEXT,
            output_path   TEXT NOT NULL,
            output_md5    TEXT,
            created_at    TEXT DEFAULT (datetime('now','localtime')),
            UNIQUE(job_id, source_path)
        );
        CREATE INDEX IF NOT EXISTS idx_mergesources_job    ON merge_sources(job_id);
        CREATE INDEX IF NOT EXISTS idx_mergesources_output ON merge_sources(output_md5);
        CREATE INDEX IF NOT EXISTS idx_mergesources_source ON merge_sources(source_md5);
    """)

    # file_relations — many-to-many replacement for single-value related_audio/related_text
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS file_relations (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            source_md5     TEXT NOT NULL,
            related_md5    TEXT NOT NULL,
            relation_type  TEXT NOT NULL,
            created_at     TEXT DEFAULT (datetime('now','localtime')),
            UNIQUE(source_md5, related_md5, relation_type)
        );
        CREATE INDEX IF NOT EXISTS idx_filerel_src  ON file_relations(source_md5, relation_type);
        CREATE INDEX IF NOT EXISTS idx_filerel_rel ON file_relations(related_md5);
    """)

    # text_content — stores actual text content for transcripts/subtitles/summaries
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS text_content (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            md5            TEXT NOT NULL,
            text_path      TEXT NOT NULL,
            content        TEXT,
            content_type   TEXT NOT NULL,
            source_md5     TEXT,
            created_at     TEXT DEFAULT (datetime('now','localtime')),
            UNIQUE(md5, content_type)
        );
        CREATE INDEX IF NOT EXISTS idx_textcontent_md5   ON text_content(md5);
        CREATE INDEX IF NOT EXISTS idx_textcontent_type ON text_content(content_type);
        CREATE INDEX IF NOT EXISTS idx_textcontent_src   ON text_content(source_md5);
    """)
    _add_column(conn, 'jobs', 'input_count', 'INTEGER DEFAULT 0')
    _add_column(conn, 'jobs', 'extra', 'TEXT')
    _add_column(conn, 'metadata', 'sha256', 'TEXT')

    # Dedup cache table
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS dedup_cache (
            source_md5  TEXT NOT NULL,
            task_type   TEXT NOT NULL,
            params_hash TEXT NOT NULL,
            output_path TEXT NOT NULL,
            output_md5  TEXT,
            created_at  TEXT DEFAULT (datetime('now','localtime')),
            PRIMARY KEY (source_md5, task_type, params_hash)
        );
        CREATE INDEX IF NOT EXISTS idx_dedup_cache ON dedup_cache(source_md5, task_type);
    """)

    conn.close()

    # Run JSON migration once after schema creation
    _maybe_migrate()
    _INIT_DONE.set()

# ── One-shot JSON → SQLite Migration ─────────────────────────────


def _migrate_legacy_db():
    """Copy vbt.db from legacy project data dir to user data dir if needed.

    This preserves user data when upgrading from a version that stored
    the database inside the project directory.  The legacy copy is left
    in place (not deleted) as a safety measure.
    """
    legacy = LEGACY_DATA_DIR / 'vbt.db'
    if not legacy.exists() or DB_PATH.exists():
        return
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(str(legacy), str(DB_PATH))
    for ext in ('-wal', '-shm'):
        lf = LEGACY_DATA_DIR / f'vbt.db{ext}'
        if lf.exists():
            shutil.copy2(str(lf), str(DB_PATH) + ext)
    print(f'[DB] Copied legacy DB from {legacy} to {DB_PATH}')


def _maybe_migrate():
    """Import .json files from legacy or user data dir into DB.

    Searches both LEGACY_DATA_DIR (project-root/data/) and DATA_DIR
    (user-data/data/) so that JSON files from either location are
    picked up during the one-time migration.
    """
    db = sqlite3.connect(str(DB_PATH))
    db.row_factory = sqlite3.Row
    count = db.execute("SELECT COUNT(*) as n FROM files").fetchone()['n']
    if count > 0:
        db.close()
        return

    migrated = False

    def _migrate_json_file(search_dir, filename, handler):
        nonlocal migrated
        jf = search_dir / filename
        if not jf.exists():
            return
        try:
            with open(jf, 'r', encoding='utf-8') as f:
                data = json.load(f)
            handler(db, data)
            db.commit()
            os.replace(str(jf), str(jf) + '.migrated.bak')
            migrated = True
            print(f'[DB] Migrated {filename} ({search_dir})')
        except Exception as e:
            print(f'[DB] Migration failed for {filename} ({search_dir}): {e}')

    def _migrate_hashes(db, hashes):
        for fp, h in hashes.items():
            db.execute(
                "INSERT OR IGNORE INTO files (filepath, md5, sha256, source_type) VALUES (?,?,?,?)",
                (fp, h.get('md5'), h.get('sha256'), h.get('source_type', 'video'))
            )

    def _migrate_bindings(db, bindings):
        entries = bindings.get('bindings', {}) if isinstance(bindings, dict) else {}
        for md5, entry in entries.items():
            if isinstance(entry, dict):
                db.execute(
                    "INSERT OR IGNORE INTO metadata (md5, filepath, audio_path, text_path, extra) VALUES (?,?,?,?,?)",
                    (md5, entry.get('filepath', ''), entry.get('audio_path'),
                     entry.get('text_path'), json.dumps(entry.get('extra', {})) if entry.get('extra') else None)
                )

    def _migrate_records(db, records):
        for rec in records:
            if isinstance(rec, dict) and 'id' in rec:
                db.execute(
                    "INSERT OR IGNORE INTO jobs (id, task_type, status, description, mode, phases, config, result, error, input_count, extra, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (rec['id'], rec.get('task_type', 'unknown'), rec.get('status', 'completed'),
                     rec.get('description'), rec.get('mode'),
                     json.dumps(rec.get('phases', [])),
                     json.dumps(rec.get('config', {})),
                     json.dumps(rec.get('result', {})),
                     rec.get('error'), rec.get('input_count', 0),
                     json.dumps({k: v for k, v in rec.items() if k in ('audio_errors', 'text_errors')}),
                     rec.get('created')))
                for s in rec.get('sources', []):
                    db.execute("INSERT INTO job_files (job_id, role, filepath, name) VALUES (?,?,?,?)",
                               (rec['id'], 'input', s.get('path'), s.get('name')))
                for o in rec.get('outputs', []):
                    db.execute("INSERT INTO job_files (job_id, role, filepath, name) VALUES (?,?,?,?)",
                               (rec['id'], 'output', o.get('path'), o.get('name')))

    # Search both directories (skip duplicate when they resolve to the same path)
    search_dirs = [LEGACY_DATA_DIR]
    if DATA_DIR.resolve() != LEGACY_DATA_DIR.resolve():
        search_dirs.append(DATA_DIR)

    for search_dir in search_dirs:
        _migrate_json_file(search_dir, 'hashes.json', _migrate_hashes)
        _migrate_json_file(search_dir, 'meta_bindings.json', _migrate_bindings)
        _migrate_json_file(search_dir, 'records.json', _migrate_records)

    db.close()
    if migrated:
        print('[DB] Migration complete. Old files renamed to *.migrated.bak')

# ── High-level Helpers ──────────────────────────────────────────

def fetch_all(sql: str, params: tuple = ()) -> list:
    """Execute SELECT and return list of dicts."""
    db = get_db()
    rows = db.execute(sql, params).fetchall()
    return [dict(r) for r in rows]

def fetch_one(sql: str, params: tuple = ()) -> dict | None:
    """Execute SELECT and return single dict or None."""
    db = get_db()
    row = db.execute(sql, params).fetchone()
    return dict(row) if row else None

def execute(sql: str, params: tuple = ()):
    """Execute INSERT/UPDATE/DELETE. Auto-commits unless inside a transaction()."""
    db = get_db()
    db.execute(sql, params)
    if not _in_transaction():
        db.commit()

def insert_or_replace(table: str, data: dict):
    """Replace INTO helper."""
    cols = ', '.join(data.keys())
    placeholders = ', '.join('?' * len(data))
    sql = f"INSERT OR REPLACE INTO {table} ({cols}) VALUES ({placeholders})"
    execute(sql, tuple(data.values()))