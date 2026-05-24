# Phase 4: MD5 统一数据库 — SPEC

## 1. 目标

统一 `hashes.json`、`meta_bindings.json`、`records.json` 为单一 SQLite 数据库，实现：
- 文件哈希一次计算，全局复用
- 元数据（字幕/音频/缩略图）MD5 键化存储
- 任务记录持久化（不丢失重启前的 JOBS）
- 原子写入（防崩溃数据损坏）
- 跨进程安全（多 worker 并发）

## 2. 技术约束

| 项目 | 约束 |
|------|------|
| 数据库 | SQLite3 (Python stdlib，零依赖) |
| 文件位置 | `{PROJECT_ROOT}/data/vbt.db` |
| 向后兼容 | 保留旧 `hashes.json`/`bindings.json`/`records.json` 读取路径 |
| 迁移策略 | 首次启动自动检测 JSON → 导入 → 保留 .bak 备份 |
| 接口兼容 | `hash_store.py` / `meta_bindings.py` 内部切换，对 `api_server.py` 零改动 |

## 3. 数据库表结构

```sql
-- Table 1: files（替代 hashes.json）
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

-- Table 2: metadata（替代 meta_bindings.json）
CREATE TABLE IF NOT EXISTS metadata (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    md5         TEXT NOT NULL,
    filepath    TEXT NOT NULL,
    audio_path  TEXT,
    text_path   TEXT,
    thumbnail_path TEXT,
    extra       TEXT,  -- JSON extension
    created_at  TEXT DEFAULT (datetime('now','localtime')),
    UNIQUE(md5, filepath)
);
CREATE INDEX IF NOT EXISTS idx_metadata_md5 ON metadata(md5);

-- Table 3: jobs（替代 records.json + JOBS dict）
CREATE TABLE IF NOT EXISTS jobs (
    id          TEXT PRIMARY KEY,
    task_type   TEXT NOT NULL,
    status      TEXT DEFAULT 'pending',
    description TEXT,
    mode        TEXT,
    phases      TEXT,  -- JSON array
    config      TEXT,  -- JSON
    result      TEXT,  -- JSON
    error       TEXT,
    created_at  TEXT DEFAULT (datetime('now','localtime')),
    updated_at  TEXT DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS idx_jobs_created ON jobs(created_at DESC);

-- Table 4: job_files（任务-文件关联）
CREATE TABLE IF NOT EXISTS job_files (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id    TEXT REFERENCES jobs(id) ON DELETE CASCADE,
    role      TEXT DEFAULT 'input',   -- input/output
    filepath  TEXT NOT NULL,
    name      TEXT
);
CREATE INDEX IF NOT EXISTS idx_jobfiles_job ON job_files(job_id);
CREATE INDEX IF NOT EXISTS idx_jobfiles_path ON job_files(filepath);
```

## 4. 模块设计

### 4.1 `src/lib/db.py` — 数据库核心

```python
DB_PATH = PROJECT_ROOT / 'data' / 'vbt.db'

def get_db() -> sqlite3.Connection:
    """Return thread-local DB connection with WAL mode."""

def init_db():
    """Create tables + indexes if not exist."""

def migrate_from_json():
    """One-time: import hashes.json + bindings.json + records.json → SQLite."""
```

### 4.2 改造清单

| 文件 | 改造点 |
|------|--------|
| `hash_store.py` | `_load()/_save()` → `db.get_db()` 读写 `files` 表 |
| `meta_bindings.py` | `load_bindings/save_bindings` → `db.get_db()` 读写 `metadata` 表 |
| `api_server.py` | `RECORDS` 全局变量 → `db.get_db()` + `JOBS` dict → `jobs` 表 |

## 5. 迁移流程

```
启动 → check data/vbt.db exists?
  ├─ 否 → init_db() + migrate_from_json() (有 .json 则导入 → .json.bak)
  └─ 是 → init_db() (幂等，CREATE IF NOT EXISTS)
```

## 6. 验收标准

- [ ] `hashes.json` / `bindings.json` / `records.json` 成功导入 SQLite
- [ ] 旧文件重命名 `.bak` 保留
- [ ] `hash_store.py` / `meta_bindings.py` 所有接口行为不变
- [ ] `api_server.py` RECORDS/JOBS 读写正确
- [ ] 数据库 WAL 模式启用，并发安全
- [ ] 无新增 pip 依赖

---

*生成时间: 2026-05-20 01:30*