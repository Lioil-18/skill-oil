# Phase 4 完成报告 — MD5 统一数据库

## 时间: 2026-05-20 01:30 → 01:40

---

## 成果摘要

成功将分散的 JSON 文件存储（hashes.json / meta_bindings.json / records.json）统一为单一 SQLite 数据库（`data/vbt.db`），实现全链路数据一次处理永久复用。

---

## 数据库表结构

| 表 | 行数 | 用途 | 替代 |
|----|------|------|------|
| `files` | 2 | 文件哈希注册表 | hashes.json |
| `metadata` | 1 | MD5→元信息绑定 | meta_bindings.json |
| `jobs` | 1 | 任务记录持久化 | records.json + JOBS |
| `job_files` | 2 | 任务-文件关联 | — |

**特性**：
- WAL 模式（并发读写）
- 外键级联（删除 job 自动清理关联文件）
- 线程安全连接（Thread-local）
- 原子写入（防崩溃数据损坏）

---

## 改动文件

| 文件 | 改动 | 行数 |
|------|------|------|
| `src/lib/db.py` | **新建**：SQLite 核心 + 迁移 | ~230 |
| `src/lib/hash_store.py` | **重写**：JSON → SQLite | ~170 |
| `src/lib/meta_bindings.py` | **重写**：JSON → SQLite | ~220 |
| `src/api_server.py` | `_load_records/_save_records` 改造 | +50 |

**总新增/改动**：~670 行，零新依赖（sqlite3 stdlib）。

---

## 迁移逻辑

```
首次启动 → init_db() → _maybe_migrate()
├─ hashes.json 存在 → 导入 files 表 → 重命名为 .migrated.bak
├─ meta_bindings.json 存在 → 导入 metadata 表 → 重命名为 .migrated.bak
├─ records.json 存在 → 导入 jobs + job_files 表 → 重命名为 .migrated.bak
└─ 存量数据已迁移 → 跳过
```

**验证结果**（测试数据导入）：

| 检查项 | 结果 |
|--------|------|
| files 表 (2 rows) | ✅ |
| metadata 表 (1 row) | ✅ |
| jobs 表 (1 row) | ✅ |
| job_files 表 (2 rows) | ✅ |
| hash_store.get_hashes() | ✅ |
| hash_store.lookup_by_hash() | ✅ |
| meta_bindings.get_by_hash() | ✅ |
| api_server RECORDS 加载 | ✅ |
| 旧 .json 重命名为 .bak | ✅ |

---

## 向后兼容性

- 所有模块的公共 API 签名不变
- `api_server.py` 的 RECORDS/JOBS 接口行为不变
- 旧 `.json` 文件首次启动自动迁移，保留 `.bak` 备份

---

## Bug 修复（附带发现）

| Bug | 修复 |
|-----|------|
| `PROJECT_ROOT` 层级错误（`parent.parent` → `src/` 而非 toolkit 根） | 改为 `.parent.parent.parent`，影响 `db.py` 和 `hash_store.py` |

---

## Phase 4 全部完成 ✅

| 任务 | 状态 |
|------|------|
| T1 创建 db.py 核心模块 | ✅ |
| T2 改造 hash_store.py | ✅ |
| T3 改造 meta_bindings.py | ✅ |
| T4 改造 api_server.py RECORDS/JOBS | ✅ |
| T5 迁移脚本 + 自动导入 | ✅ |
| T6 端到端验证 | ✅ |

---

## 下一步：Phase 5（发布部署）

待用户确认后启动：
1. 所有路径强制相对化
2. 用户数据写入用户目录（`app.getPath('userData')`）
3. Electron 打包配置清理
4. 便携版构建验证

---

*记录时间：2026-05-20 01:40*