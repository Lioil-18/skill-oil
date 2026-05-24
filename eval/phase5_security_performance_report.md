# Phase 5: 数据安全、环境兼容与安装分发评估报告

> **评估日期**: 2026-05-24
> **覆盖维度**: D6(数据安全/完整性) + D8(错误处理/恢复) + 补充 D4/D5/D10/D11
> **累计检查点**: 34
> **发现: 22 个问题 (S-1 ~ S-22)**

---

## 一、D6: 数据安全与完整性 (12 个发现)

### 1.1 凭证存储

#### S-1 🟡 P3: API Key 存储于明文 JSON 文件

**证据**: `config_manager.py` → `user_config.json` 直接存储 `llm.api_key` 和 `subtitle.hf_token` 为纯文本。

```python
# config_manager.py DEFAULTS
'llm': {'api_key': '', ...},
'subtitle': {'hf_token': '', ...},
```

**评估**: AppData 目录是用户专属且受 Windows 权限保护。项目已做"配置方案 C: 信任 AppData 权限"的明确决策。对于桌面应用来说可以接受。项目中 `_mask_sensitive()` 对 GET 端点的掩码处理恰当 (`sk-***abcd`)。

**但**: 用户可能在非专用机器、共享环境或云桌面上运行，AppData 的权限保护不够。无加密静止数据。

**建议**: 考虑使用 Windows DPAPI (`CryptProtectData`) 加密敏感的凭证字段。如果保持纯文本，至少在设置 UI 中加一条说明"密钥存储在本地 AppData 文件夹中，不会上传"。

---

#### S-2 🔴 P1: API Key 通过命令行参数传递给子进程

**证据**: `api_server.py` 的 LLM 端点将 `api_key` 作为 CLI 参数传递:

```python
# api_server.py:2403-2404
if api_key:
    args += ['--api-key', api_key]
result = _run_py('llm_optimizer.py', transcript, *args)
```

在 Windows 上，命令行参数对**所有运行中的进程可见**——任务管理器→详细信息→命令行列直接暴露 API 密钥。任何在系统上运行的进程都可以读取另一个进程的命令行。

**影响**: 运行 LLM 操作（优化/摘要/排序）期间，DeepSeek/OpenAI API 密钥完全暴露在 Windows 进程列表中。这是桌面应用中的高危安全漏洞——API 密钥泄露可能导致未授权使用、费用损失。

**建议**: 将 API 密钥通过环境变量 (`subprocess.Popen(..., env={...})`) 或临时文件（写入后立即读取并删除）传递给子进程，绝不通过命令行。

---

#### S-3 ✅ 良好: config.yaml 迁移中不迁移 API 密钥

**证据**: `config_manager.py → migrate_from_yaml()`:

```python
# api_key intentionally NOT migrated
# hf_token intentionally NOT migrated
```

从旧版 config.yaml 自动迁移时，不会搬运敏感的 API 密钥字段。正确。

---

#### S-4 ✅ 良好: HuggingFace Token 验证三层流程

**证据**: `/api/config/test-hf` 端点执行三段验证:
1. `HfApi().whoami(token=...)` → 验证 token 有效性
2. 检查 pyannote 模型许可协议 → 确认用户已签署
3. 区分错误类型: `invalid_token` / `rate_limit_exceeded` / `network_error`

返回的结构化错误 (`error_type` + `error` + `solution`) 对 UX 很有帮助。

---

### 1.2 注入与输入验证

#### S-5 ✅ 良好: SQL 注入防护完整

**证据**: `db.py` 中所有查询使用参数化占位符 `?`:

```python
db.execute("INSERT OR IGNORE INTO files (filepath, md5, sha256, source_type) VALUES (?,?,?,?)", ...)
db.execute("INSERT INTO job_files (job_id, role, filepath, name) VALUES (?,?,?,?)", ...)
```

唯一的 f-string 用法在 `_add_column()` 中，只接受来自 schema migration 的硬编码参数，不暴露用户输入。

**例外**: `conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")` — 但 table/col/typ 全部来自 `init_db()` 中的硬编码调用，无外部输入。安全。

---

#### S-6 ✅ 良好: 子进程命令注入防护

**证据**: `_run_cmd()` 使用 `subprocess.Popen(cmd, ...)` 数组形式，而非 shell 字符串:

```python
proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, ...)
```

`cmd` 参数始终是 list[str]，`shell=True` 从未被设置。即使用户提供的文件路径包含空格或特殊字符（如 `'; rm -rf /'`），也不会被 shell 解析。

---

#### S-7 🟡 P3: 文件路径无路径遍历验证

**证据**: 所有端点接受用户提供的文件路径并直接传递给 `os.path.isfile()`:

```python
# transcribe_text
for vp in files:
    vp = str(vp)
    if not os.path.isfile(vp):
        ...
```

`os.path.isfile()` 在无效路径上返回 False，`os.path.join()` 规范化路径。不存在路径遍历安全问题（用户无法访问父目录文件），但也没有显式验证文件在预期的输出/视频目录内。

**评估**: 对于本地桌面应用来说风险极低。用户已经以自己身份运行他们拥有的文件。这是一个形式上的漏洞，而非实际可利用的漏洞。

---

#### S-8 🟡 P3: config_update 接受无验证的任意键

**证据**: `config_update` 端点直接写入任何传入的键:

```python
def config_update():
    data = request.json or {}
    for key, val in data.items():
        if key in known_sections and isinstance(val, dict):
            update_section(key, val)
        elif '.' in key:
            set_value(key, val)
        else:
            set_value(key, val)
```

如果前端发送 `{"llm": {"api_key": "invalid"}}` 而没有验证，它会直接写入。`config_manager.py` 使用 `deep_merge` —— 现有键被覆盖。前端 UI 是唯一的验证层。

**建议**: 为关键字段添加后端验证（例如: `port_range_start` 必须是 1024-65535，`device` 必须是 'cpu' 或 'cuda'）。

---

### 1.3 数据库完整性

#### S-9 🟡 P2: 数据库无定期一致性检查

**证据**: 唯一的数据库清理是 `dedup_cache` 的 `flush_stale()`，仅在启动时执行（Phase 2 已记录）。没有:

- 跨表外键验证（file_relations 中的 source_md5 是否存在）
- metadata 中的孤儿条目（无对应 files 条目）
- merge_sources 中的过期条目（源文件已删除）

这与 Phase 2 的 F-7.2 一致。`ON DELETE CASCADE` 配置在 job_files 和 merge_sources 上，但如果通过手动 DB 操作删除 jobs 行而非通过 `DELETE FROM`，级联不会触发。

**建议**: 实现一个 `/api/db/verify` 健康端点，或定期的后台一致性验证。`PRAGMA foreign_key_check` 是免费的。

---

#### S-10 ✅ 良好: 事务安全

**证据**: `db.py → transaction()` 正确实现了 BEGIN/COMMIT/ROLLBACK:

```python
with transaction():
    execute('INSERT INTO jobs ...')
    execute('INSERT INTO job_files ...')
```

异常会触发回滚。嵌套事务正确计数（depth tracking）。WAL journal 模式提供崩溃安全。

---

#### S-11 🟡 P3: db_path 硬编码为单一文件

数据库位置固定为 `%APPDATA%\VideoBatchToolkit\data\vbt.db`。没有配置开关来更改它。如果 AppData 损坏或磁盘已满，DB 无法恢复。

---

## 二、D8: 错误处理与恢复 (10 个发现)

### 2.1 进程崩溃恢复

#### S-12 🔴 P1: API 服务器崩溃无自动重启

**证据**:

在 `main.js` 中:
```javascript
apiProcess.on('close', (code) => {
    console.log('[API] exited:', code)
    removePidFile()
    // 无重启逻辑
})
```

`restartApiServer()` 函数存在（255 行），但仅在手动触发时调用（IPC `api:restart-server`）。API 进程因未处理异常崩溃时，前端停留在已损坏的状态。用户需要手动重启应用。

当 API 进程崩溃时:
- 前端 spinner 永久旋转（等待 API 响应）
- 当前任务进度丢失（Python 内存中的 JOBS 字典随进程消失）
- 用户不知道发生了什么 —— 没有崩溃通知（Phase 3 的 L5 问题）

**建议**: 添加 `apiProcess.on('close', () => restartApiServer())`，设置指数退避和最大重试次数（例如 3 次）。发送 IPC 事件通知前端"后端崩溃，正在重启..."。

---

#### S-13 🟡 P2: daemon 线程崩溃静默无声

**证据**: `_do_merge_all` 等长时间运行的任务作为 daemon 线程启动:

```python
threading.Thread(target=_do_merge_all, args=(job_id, data), daemon=True).start()
```

如果 `_do_merge_all` 内发生未处理的异常:
1. 线程静默死亡
2. `JOBS[job_id]` 永久停留在 'running' 状态
3. 前端 `pollJob()` 每 2 秒轮询一次，_永久运行_（没有 DEADLINE 超时检查）
4. 用户点击"中止" → JOBS 状态设置为 aborted，但没有进程可杀，线程已死

**建议**: 将 daemon 线程的主要代码包裹在 try/except 中。在异常块中将 `JOBS[job_id].status` 设置为 `'error'` 并包含错误信息。前端 DEADLINE 应强制设置最终超时（例如 3600 秒，有这个机制但未用于所有端点）。

---

#### S-14 🟡 P2: JOBS 字典状态在崩溃时丢失

**证据**: `JOBS` 字典纯在内存中。API 进程重启 → 所有任务历史消失。没有持久化作业状态。

如果用户在运行长时间合并（例如 30 分钟编码）时重启应用 → 编码进程仍在运行但无法再被引用。下一次合并会尝试写入相同的输出文件，可能与之前的进程冲突。

---

#### S-15 🟡 P3: 孤儿 FFmpeg 进程在快速连续退出时

**证据**: `_kill_tree()` 使用 `taskkill /F /T /PID` 杀掉进程树。而 `app.on('before-quit')` 调用 `killApiProcess()`。但如果 Electron 崩溃（而不是正常退出）:
1. `before-quit` 不会被触发
2. API 进程成为孤儿
3. 任何运行中的 FFmpeg 进程不会被清理

Windows 会回收它们（它们在用户会话中），但输出文件可能损坏/不完整。

**建议**: 在启动时扫描孤儿进程——检查 PID 文件和进程存活状态。如果上次 API 进程仍在运行，在启动新的之前先杀掉它（这个已有实现，在 main.js 中有孤儿 PID 检测）。

---

### 2.2 中止安全

#### S-16 🟡 P2: 中止不清理部分文件/数据库条目

**证据**: 合并任务被中止时:
```python
with JOBS_LOCK:
    if JOBS[job_id].get('status') == 'aborted':
        _kill_tree(enc_proc)
        break
```

但运行中止时:
- `merge_sources` 可能已有部分行
- 输出文件可能已部分写入（FFmpeg `-y` 覆盖现有文件）
- `JOB_PROCESSES` 条目保留引用
- 未发送任何"已中止"事件通知前端

**建议**: 在中止逻辑中添加清理步骤 —— 删除部分输出文件，回滚当前事务，将作业状态设置为 'aborted' 并附上清理步骤。

---

#### S-17 🟡 P3: pyannote 取消不会停止线程

**证据**: `pyannote_cancel` 端点:

```python
_pyannote_jobs[job_id]['status'] = 'cancelled'
# Thread 仍在运行
```

线程正在 `snapshot_download()` 上阻塞（网络 I/O）。无法在 Python 中终止线程。状态被标记为取消，但线程继续直到完成下载。用户体验到延迟的取消。

---

### 2.3 错误传播

#### S-18 ✅ 良好: apiFetch 规范化错误形状

**证据**: Electron 的 `apiFetch()` 将所有错误标准化为 `{code, msg, detail}`:

```javascript
if (data && !data.ok && !resp.ok) {
    if (!data.error || typeof data.error === 'string') {
        data.error = { code: data.error || 'UNKNOWN', msg: ... }
    }
}
```

区分超时（`TIMEOUT`）和网络错误（`NETWORK`），并带有建议消息。一致、可预期。

---

#### S-19 🟡 P3: Flask 不传播错误到 Electron 健康检查

**证据**: `waitForApi()` 只检查 `/api/health` 返回 `200`。如果服务器运行正常但处于降级状态（例如数据库损坏但服务器存活），健康检查仍然通过。没有区分"存活但不可用"和"正常运行"的深度健康检查。

---

## 三、D4/D5 补充: 环境兼容与运行稳定性

### 3.1 路径处理

#### S-20 ✅ 良好: 跨平台路径

**证据**: `pathlib.Path` 在整个 Python 代码中使用。`os.path.join()` 在 Electron 中使用。平台检测逻辑（`sys.platform == 'win32'`）处理 Windows 特定行为。APPDATA 后备路径处理边缘情况。

路径编码: `subprocess` 在 Python 端使用 `encoding='utf-8', errors='replace'`。FFmpeg 日志文件使用 `encoding='utf-8', errors='replace'`。

### 3.2 首次运行

#### S-21 🟡 P2: 首次运行体验部分完成

**证据**: 依赖链:
1. 用户安装 VBT → 启动应用
2. Electron 启动 → `startApiServer()` → 生成 API 后端
3. `waitForApi(20000)` → API 无响应 → 显示错误对话框，退出

但首次运行不检查:
- FFmpeg/FFprobe 是否已安装且可运行
- Python 是否正确安装（开发模式下）
- 模型文件是否已下载
- 输出目录是否可写

首次运行向导（Phase 3 的 L4-2 提到）存在但可能不完整。环境检查 API（`/api/env/check`）存在但不自动运行。用户可能进入一个所有按钮因缺少依赖而失败的状态。

**建议**: 首次启动时自动运行环境检查。如果关键依赖缺失，显示分步向导以安装它们。

---

### 3.3 版本升级

#### S-22 🟡 P3: 升级路径无验证

**证据**: `_maybe_migrate()` 处理从 JSON→DB 的升级。但 `init_db()` 的 `ALTER TABLE ADD COLUMN` 方法虽然安全，但假设所有列迁移成功。没有版本号跟踪或 schema 版本检查。如果用户从 v2.0 升级，没有升级操作路径。

**建议**: 在 `_meta` 表中添加 schema 版本。启动时：检查当前版本 vs 期望版本，运行任何缺失的迁移。

---

## 四、D10/D11 补充: 安装分发与本地化

### 4.1 NSIS 安装器

NSIS 安装器（`scripts/installer.nsi`）正确:
- 安装到 `%LOCALAPPDATA%\Programs\VideoBatchToolkit`（当前用户，无需管理员权限）
- 创建 AppData 中的用户数据目录（静态安装器创建 `data/`、`logs/`、`temp/`）
- 在开始菜单和桌面添加快捷方式
- 卸载时移除所有安装的目录，但**不会触及 `%APPDATA%\VideoBatchToolkit` 中的用户数据** ← 这是正确的设计，保护用户数据
- 使用 LZMA 压缩，请求执行级别: 用户

缺失:
- 无数字签名 → Windows SmartScreen 会在下载时显示警告
- 无安装时选项（自定义输出目录等）
- 无首次运行检查（依赖检测推迟到应用启动时）

### 4.2 本地化

编码处理正确:
- `.nsi` 文件使用 UTF-8 BOM
- Python 文件使用 `# -*- coding: utf-8 -*-`
- `json.dump(ensure_ascii=False)` 用于配置
- `subprocess` 使用 `encoding='utf-8', errors='replace'`
- `MUI_LANGUAGE "SimpChinese"` 在 NSIS 中

中文路径处理: `os.path` 操作原生支持 Windows 上的 Unicode。路径处理中未使用字符串编码/解码。应该支持中文文件名和目录。

---

## 五、统计

| 严重性 | 数量 | 关键问题 |
|--------|------|---------|
| 🔴 P1 | 2 | S-2(API Key 暴露在进程列表中), S-12(API 崩溃无恢复) |
| 🟡 P2 | 5 | S-9(无 DB 一致性检查), S-13(daemon 崩溃静默), S-14(JOBS 状态丢失), S-16(中断不清理), S-21(首次运行不完整) |
| 🟡 P3 | 8 | S-1(明文密钥), S-7(无路径验证), S-8(配置无验证), S-11(硬编码 DB 路径), S-15(孤儿进程), S-17(取消不停止), S-19(健康检查浅), S-22(无升级路径) |
| ✅ 良好 | 7 | S-3(迁移密钥安全), S-4(HF token 验证), S-5(SQL 注入防护), S-6(命令注入防护), S-10(事务安全), S-18(错误规范化), S-20(跨平台路径) |

**Phase 5 合计: 22 个发现**

---

## 六、交叉验证: Phase 1-4 链接

**与根因 E 相关 (无主动资源管理):** S-13(后台线程无错误看门狗), S-14(内存中作业无持久化), S-15(孤儿进程), S-16(中止不清理) — 全部是资源管理被忽视的症状。

**与根因 F 相关 (用户无感知):** S-12(API 崩溃 → 用户不知道), S-19(浅健康检查 → 假阳性)

**与根因 H 相关 (API 哲学偏移):** S-2(命令行传递密钥 → 实现便利 > 安全), S-8(配置无验证 → 信任前端 > 信任后端)

**元根因 (原型思维):** S-12(无自动重启 → "原型时手动重启就行"), S-22(无升级路径 → "总是全新安装"), S-21(首次运行不完整 → "开发者已经知道需要什么")

---

*Phase 5 完成。请确认后进入 Phase 6 (全局交叉验证与最终复盘)。*