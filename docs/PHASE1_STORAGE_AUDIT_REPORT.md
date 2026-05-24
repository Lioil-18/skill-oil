# 数据存储迭代架构与全局联动复核报告

## Phase 1 — 数据库架构专项复核

---

## 一、当前数据库表结构分析

### 1.1 表结构全景

| 表名 | 用途 | 维度 | 关键缺陷 |
|------|------|------|----------|
| `files` | 独立文件记录 | filepath(UNIQUE), md5, sha256, source_type, file_size, related_audio(TEXT), related_text(TEXT), related_source(TEXT) | related_* 字段为单值TEXT，不支持一对多 |
| `metadata` | MD5↔元信息绑定 | md5, filepath, audio_path, text_path, extra(JSON) | 与files表字段大量重复，双写一致性风险 |
| `jobs` | 任务历史 | id(TEXT PK), task_type, status, config(JSON), result(JSON) | 设计合理 |
| `job_files` | 任务输入/输出文件 | job_id(FK→jobs), role, filepath | 仅记录任务级临时关联，非持久溯源关系 |
| `dedup_cache` | 去重缓存 | source_md5, task_type, params_hash, output_path, output_md5 | output_md5 字段存在但从未被写入 |

### 1.2 独立关联关系表：不存在

设计要求的三类持久关联关系**均无独立表**：

| 设计要求 | 现状 | 评级 |
|----------|------|------|
| 原始视频↔生成音频（一对多） | files.related_audio (TEXT, 仅存单条路径) | ❌ P0 |
| 原始视频↔生成文案（一对多，4类格式） | files.related_text (TEXT, 仅存单条路径) | ❌ P0 |
| 合并视频↔组成原始视频（多对多） | 不存在；依赖 job_files（任务临时记录） | ❌ P0 |

---

## 二、全流程 MD5 生成时机验证

| 文件类型 | MD5 是否计算 | 调用位置 | 方法 | 评级 |
|----------|:---:|------|------|:---:|
| 导入的原始视频 | ✅ | api_server.py L280, L1222, L1245, L1311, L1409, L1682 | compute_and_store(vp) | ✅ |
| 生成的音频 | ✅ | api_server.py L1243, L1411 | compute_and_store(ap) | ✅ |
| 生成的文案 | ✅ | api_server.py L1309, L1407 | compute_and_store(tp) | ✅ |
| **生成的合并视频** | **❌** | **从未调用** | 缺失 | **🔴 P0** |

### 致命发现：合并输出视频无 MD5

`_do_merge_all()` 函数执行 FFmpeg 合并后产出 `output_path`，但**自始至终从未调用 `compute_and_store(output_path)`**。

证据：
- L2278: `output_path = str(OUTPUT_DIR / f'{output_name}.mp4')` — 定义输出路径
- L2425: `os.path.getsize(output_path)` — 读取文件大小用于记录
- L2430: ffprobe 探针获取分辨率和帧率
- **全函数零次 `compute_and_store(output_path)`** ← 缺失

这意味着：用户完成了合并操作后，合并视频在数据库中没有任何 MD5 记录，无法建立溯源关系。

---

## 三、永久记录机制验证

### 3.1 物理删除 ↔ DB 记录同步

| 删除位置 | 上下文 | DB 记录状态 | 评级 |
|----------|------|------------|:---:|
| L1791: `os.remove(concat_path)` | merge temp concat file | 正常（临时文件） | ✅ |
| L2171: `os.remove(batch_path)` | batch file | 正常（临时文件） | ✅ |
| L2203: `os.remove(str(fp))` | 清除下载缓存 | 未更新 | ⚠️ P1 |
| L2421: `os.remove(concat_path)` | _do_merge_all concat | 正常（临时文件） | ✅ |
| L2423: `os.remove(stderr_path)` | _do_merge_all stderr | 正常（临时文件） | ✅ |
| L2431: `os.remove(output_path)` | _do_merge_all abort | **未更新 DB** | ⚠️ P1 |

**结论**：当真正的资产文件被删除时，`files` 表中对应的记录**不会被更新**，但也不会被删除（因为没有 `DELETE FROM files` 调用）。这实际上"被动"地保留了记录——记录保留，但没有"缺失"标记。

### 3.2 卸载/重装持久化

| 场景 | 行为 | 评级 |
|------|------|:---:|
| 卸载程序 | USER_DATA_DIR (`%APPDATA%/VideoBatchToolkit/`) 独立于安装目录，不会被卸载器删除 | ✅ |
| 重装覆盖 | `init_db()` 使用 `CREATE TABLE IF NOT EXISTS`，不会覆盖已有数据 | ✅ |
| 从旧项目目录迁移 | `_migrate_legacy_db()` 自动复制 `data/vbt.db` 到 `USER_DATA_DIR` | ✅ |
| 清理 %APPDATA% | 用户主动删除 → 数据丢失；无内置备份机制 | ⚠️ P2 |

---

## 四、数据有效性校验机制验证

### 4.1 操作前校验覆盖

| 操作 | 校验 DB 记录存在？ | 校验物理文件存在？ | 评级 |
|------|:---:|:---:|:---:|
| 音频提取 (extract_audio) | ❌ | ✅ L1206 `if not os.path.isfile(vp)` | ⚠️ |
| 文案提取 (extract_subtitle) | ❌ | ✅ L1293 `if not os.path.isfile(vp)` | ⚠️ |
| 合并 (merge_all) | ❌ | ✅ L2289 `if os.path.isfile(fp)` | ⚠️ |
| 文件哈希 (compute_and_store) | ❌ | ✅ hash_store.py `if not os.path.isfile(filepath)` | ⚠️ |

**结论**：所有操作仅校验物理文件存在，**从不校验数据库记录**。没有"记录存在但文件缺失→标记缺失→触发重新提取/导入"的逻辑链路。

### 4.2 "缺失"状态标记：不存在

`files` 表没有 `status` 字段（如 `'exists'` / `'missing'`）。文件缺失只能通过在运行时 `os.path.isfile()` 判断，没有持久化的缺失记录。

### 4.3 MD5 重新计算策略：有缺陷

`compute_and_store()` 的代码：
```python
h = compute_hashes(filepath)  # ALWAYS computes hash
conn.execute("INSERT OR REPLACE INTO files ...", ...)  # overwrites
```

**问题**：从不检查数据库中是否已有该文件的 MD5，每次都重新计算。这违反了"MD5仅在文件首次导入/生成时计算一次，永久不变"的原则。高并发场景下大量文件被重复计算，浪费 CPU 和 I/O。

### 4.4 缺失文件 MD5 校验导入：不存在

没有实现"选择文件→计算MD5→与数据库比对→一致则更新路径/不一致则拒绝"的完整导入校验链。`dedup_cache` 的 `output_md5` 字段存在但从**未被写入**。

---

## 五、关联关系存储机制验证

### 5.1 `associate()` 一对一强覆盖

```python
def associate(source_file, related_file, relation):
    if relation == 'audio':
        conn.execute('UPDATE files SET related_audio=? WHERE filepath=?', ...)
    elif relation == 'text':
        conn.execute('UPDATE files SET related_text=? WHERE filepath=?', ...)
```

**问题**：
- 每次调用**覆盖**之前的关联：一个视频多次提取音频，只有最后一条记录被保留
- 一个视频提取 4 种文案格式，只有最后一种的关联被保留
- 没有存储操作参数（格式、CRF、模型等）

### 5.2 合并视频溯源：完全缺失

合并视频的溯源关系仅存在于 `job_files` 表（任务级、临时性），没有独立的持久化关联表。当用户查看历史记录时，合并视频 → 哪些源视频的映射关系不可查询。

---

## 六、文案特殊存储机制验证

### 6.1 文字内容存储：不存在

设计要求"数据库同时存储文案文件MD5 + 4类格式的完整文字内容"，当前实现：

- `dedup_cache.output_path`：存文案文件的磁盘路径 ← 有
- `dedup_cache.output_md5`：字段存在但从未写入 ← 无
- **文字内容**：未存储在数据库中 ← **P0 缺失**

### 6.2 "已有文案直接生成文件"：不存在

没有实现"提取前校验数据库文字内容→存在则直接生成文件→无需重复识别"的逻辑。当前的 dedup 仅基于 `source_md5 + task_type + params_hash` 缓存 `output_path`，但没有存储文字内容本身。

---

## 七、历史数据兼容性

| 迁移场景 | 机制 | 评级 |
|----------|------|:---:|
| `hashes.json` → `files` 表 | `_maybe_migrate()` → `_migrate_hashes()` | ✅ |
| `meta_bindings.json` → `metadata` 表 | `_maybe_migrate()` → `_migrate_bindings()` | ✅ |
| `records.json` → `jobs`/`job_files` 表 | `_maybe_migrate()` → `_migrate_records()` | ✅ |
| 旧项目 `data/vbt.db` → 用户目录 | `_migrate_legacy_db()` | ✅ |
| 旧格式 WAL/SHM 文件迁移 | `_migrate_legacy_db()` | ✅ |
| **将来 schema 版本升级** | **无** | **P1** |

---

## 八、核心风险汇总

### P0（致命 — 数据完整性问题）

| 编号 | 问题 | 影响 |
|------|------|------|
| **P0-1** | 合并输出视频无 MD5 记录 | 合并视频无法参与去重、关联、溯源，数据关系弹窗缺少合并文件记录 |
| **P0-2** | 关联关系存储为单值覆盖（related_audio/related_text），不支持一对多 | 多格式输出丢失历史关联 |
| **P0-3** | 合并视频↔源视频(多对多)溯源关系完全缺失（需要独立的 merge_sources 表） | 数据关系弹窗"合并文件溯源"标签页无数据可展示 |
| **P0-4** | 文案文字内容不存储在数据库中（需新增 text_contents 表） | 文案提取不可复用，文件丢失即数据永久丢失 |
| **P0-5** | output_md5 字段存在但从未写入 | dedup_cache 缓存不可信，无法用于 MD5 校验导入 |

### P1（严重 — 功能缺失）

| 编号 | 问题 | 影响 |
|------|------|------|
| **P1-1** | `files` 表无 `status` 字段（exists/missing） | 无法标记文件缺失状态 |
| **P1-2** | 无"缺失文件 MD5 校验导入"逻辑 | 用户无法恢复丢失文件 |
| **P1-3** | `compute_and_store()` 不检查已有记录，每次都重算 | 违反"首次计算一次"原则，浪费算力 |
| **P1-4** | 无 schema 版本号 | 未来改表结构无法自动升级 |
| **P1-5** | `metadata` 表与 `files` 表字段大量重复（md5, sha256, filepath） | 双写一致性风险 |

### P2（一般）

| 编号 | 问题 |
|------|------|
| P2-1 | 无内置备份机制，用户清理 %APPDATA% 即全部丢失 |
| P2-2 | `get_hashes()` 只返回当前存在的列，不提示字段缺失 |
| P2-3 | dedup_cache 无 TTL 过期机制 |

---

## 九、Phase 1 结论

当前数据库架构是 **Phase 4 改造的半成品**：
- ✅ 基础框架完整（WAL模式、线程安全、双写接口、JSON→SQLite迁移）
- ✅ 用户数据目录隔离（卸载不丢数据）
- ❌ **三个 P0 级关联关系全部缺失**（一对多、多对多、文字内容存储）
- ❌ **合并输出视频无 MD5**（数据完整性断裂点）
- ❌ **缺失校验/导入链路不存在**（不能支撑"删除文件不删记录"的核心设计目标）

**需在 Phase 2-7 的每个模块复核中持续回归这些 P0 缺陷。**

---

**等待确认后进入第二阶段。**