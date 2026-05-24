# Phase 5 完成报告：全局路径兼容性 + 用户数据隔离

**时间**: 2026-05-20 02:25 GMT+8
**原则**: 最小增量修复，100% 兼容现有数据结构
**验证**: 5/5 测试通过，10/10 文件编译成功

---

## 修改清单

| 文件 | 变更类型 | 变更内容 |
|------|---------|---------|
| `src/lib/db.py` | 新增 + 重构 | `get_user_data_dir()`、`_migrate_legacy_db()`、`_maybe_migrate()` |
| `src/lib/hash_store.py` | 重写 | 底层改用 db.py SQLite，移除 JSON 文件 IO |
| `src/lib/meta_bindings.py` | 重写 | 底层改用 db.py SQLite，移除 JSON 文件 IO |
| `src/api_server.py` | 修改 | `_load_records`/`_save_records` 改 SQLite、新增 `_ffmpeg_bin()`、修复 legacy paths |
| `src/thumbnail.py` | 修改 | 缓存目录移至用户 AppData、跨平台 ffmpeg 路径 |

---

## 修复详情

### 1. 用户数据目录隔离 (P1)
- **db.py**: 新增 `get_user_data_dir()` → `VBT_DATA_DIR` env 或平台默认 (`%APPDATA%\VideoBatchToolkit`)
- **DATA_DIR** 从 `项目/data/` → `用户AppData/data/`，升级/重装不丢数据
- **thumbnail.py**: 缩略图缓存从 `项目/data/thumbnails/` → `用户AppData/VideoBatchToolkit/thumbnails/`

### 2. 旧数据自动迁移 (P1)
- **DB 迁移**: `_migrate_legacy_db()` 检测旧 `项目/data/vbt.db` → 复制到用户目录（保留原副本）
- **JSON 迁移**: `_maybe_migrate()` 检测 `hashes.json` / `records.json` → 导入 SQLite → 重命名为 `.migrated.bak`
- **关键 Bug 修复**: `_migrate_legacy_db()` 必须在 `sqlite3.connect()` 之前运行，否则空 DB 先创建导致迁移跳过

### 3. 跨平台 ffmpeg 路径 (P2)
- **api_server.py**: 新增 `_ffmpeg_bin(name)` → Windows 加 `.exe`，Unix 不加
- **thumbnail.py**: `_auto_find_ffmpeg()` 同步适配

### 4. api_server.py 路径清理
- `init_cache(str(PROJECT_ROOT))` → `init_cache()`（用默认用户目录）
- `RECORDS_FILE` 指向用户 data 目录
- 所有 `ffmpeg.exe`/`ffprobe.exe` 硬编码 → `_ffmpeg_bin()`

---

## 测试结果

```
Test 1: User data dir location      ✅
Test 2: Legacy DB migration         ✅ (Copied legacy DB → user dir)
Test 3: JSON migration              ✅ (Migrated records.json → SQLite)
Test 4: Thumbnail cache             ✅ (Cache dir: %APPDATA%\VideoBatchToolkit\thumbnails)
Test 5: Cross-platform ffmpeg       ✅ (Platform-aware .exe suffix)
```

---

## 待办 (全部完成 ✅)

- ✅ **Electron 前端** (`main.js`): 已注入 `VBT_DATA_DIR` 和 `VBT_OUTPUT_DIR` 至 Python 进程环境。路径逻辑与 `db.py` 的 `get_user_data_dir()` 一致。Node.js 语法检查通过。

---

## 编译验证

```
src\lib\db.py             ✅
src\lib\hash_store.py      ✅
src\lib\meta_bindings.py   ✅
src\api_server.py          ✅
src\thumbnail.py           ✅
src\lib\ffprobe_reader.py  ✅
src\lib\whisper_manager.py ✅
src\lib\llm_client.py      ✅
src\lib\voice_extractor.py ✅
src\lib\smart_sorter.py    ✅
```

---

**Phase 5 核心目标已完成：用户数据与项目目录完全解耦，支持升级/重装不丢数据。**