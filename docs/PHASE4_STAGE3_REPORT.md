# Stage 3 修复完成 — 构建 / 部署 / 清理 (2026-05-20)

## 执行结果: 6/6

### S3-1: B1 — build_sfx.ps1 硬编码路径 → ✅

**修复**: 路径全面改为 `$PSScriptRoot` + `Join-Path`。
- `$workDir = 'C:\Users\36434\...'` → `$workDir = Split-Path -Parent $PSScriptRoot`
- 所有硬编码字符串拼接 → `Join-Path`
- `$version = '2.0.0'` 提取为变量（非硬编码）

### S3-2: S2 — Release ZIP 防 config.yaml 泄露 → ✅

**修复**: `build_portable.ps1` 在复制 example 前**显式删除**源 config.yaml（belt-and-suspenders）。
```
Explicitly remove source config.yaml if copied → Copy-Item from example
```
加上 Stage 1 已将源文件 api_key 替换为 placeholder，双重保护零泄露。

### S3-3: ID-1 — install_deps.ps1 路径 + 版本检查 → ✅

**修复**:
- `$PROJECT_ROOT` 改用 `(Resolve-Path (Join-Path $SCRIPT_DIR "..")).Path` — 无论从哪个工作目录运行都能正确解析为绝对路径
- `$major -ge 3 -and $minor -ge 10` → `($major -gt 3) -or ($major -eq 3 -and $minor -ge 10)` — 修复 Python 4.x 被误拒

### S3-4: R1 — api_server.py RECORDS_FILE 注释 → ✅

添加 Legacy/Bridge migration 注释，明确 `RECORDS_FILE` 是为 db.py 的 `_maybe_migrate()` 保留的迁移桥接。

### S3-5: R2 — App.vue 调试日志清理 → ✅

`openSettings()` 中的 2 行 `console.log('[VBT] ...')` 移除。函数精简为 1 行。

### S3-6: R3 — App.vue 日志操作反馈 → ✅

- `copyLogs()`: 添加 `.then(onFulfill, onReject)` → `addLog('日志已复制到剪贴板', 'info')` / `addLog('日志复制失败', 'error')`
- `saveLogs()`: 末尾添加 `app.addLog('日志已保存', 'info')`

## 验证

| 文件 | 检查 | 结果 |
|------|------|------|
| api_server.py | Python compile | ✅ |
| build_sfx.ps1 | PS Tokenize | ✅ |
| build_portable.ps1 | PS Tokenize | ✅ |
| install_deps.ps1 | PS Tokenize | ✅ |
| App.vue | Braces balanced | ✅ 36/36 |

## 改动文件 (6 个)

| 文件 | 改动类型 |
|------|---------|
| `scripts/build_sfx.ps1` | 硬编码路径 → $PSScriptRoot |
| `scripts/build_portable.ps1` | 路径修复 + config.yaml 强制排除 |
| `scripts/install_deps.ps1` | Resolve-Path + Python 4.x 兼容 |
| `src/api_server.py` | RECORDS_FILE 注释 |
| `ui/src/App.vue` | console.log 清理 + 日志操作反馈 |

## Stage 3 后状态

```
全部修复策略完成
P0: 0 (全部清零)
P1: 2 (B3 便携版缺Python/Node → 延后/设计决策，非bug)
P2: 5 (剩余 → 非阻塞，可在后续迭代处理)
```