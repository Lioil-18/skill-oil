# Whisper 模型下载/删除功能 — 实现报告

**时间**: 2026-05-17 22:15–22:50 GMT+8
**状态**: ✅ 全部完成并端到端验证

---

## 需求
1. 已下载的 Whisper 模型默认保存（faster-whisper 缓存机制）
2. 模型卡片显示「下载」或「删除」按钮
3. 当前使用中的模型不可删除

---

## 修改文件清单

### 新增/修改后端

| 文件 | 改动 |
|------|------|
| `src/lib/whisper_manager.py` | 新增 `download_model()`、`delete_model()`、`get_model_info()` 方法；修复 `_model_downloaded()` 多路径检测（同时检查 `~/.cache/` 和 `%LOCALAPPDATA%`） |
| `src/api_server.py` | 新增端点：`POST /api/whisper/download/<model_name>`、`DELETE /api/whisper/models/<model_name>` |

### 前端 IPC 绑定

| 文件 | 改动 |
|------|------|
| `src/electron/preload.js` | 新增 `whisperDownload`、`whisperDelete` |
| `src/electron/main.js` | 新增对应 IPC handler（`DELETE` 方法用 `encodeURIComponent` 拼路径） |

### 前端 UI（App.vue）

| 改动 | 说明 |
|------|------|
| 模型卡片模板重构 | 三个状态徽章：使用中（绿）/ 已下载（蓝）/ 未下载（灰） |
| 操作按钮 | 已下载→🗑 删除；未下载→⬇ 下载；当前模型无按钮 |
| 进度条 | 下载中显示渐变进度条 + 百分比 |
| 防误操作 | 删除前 `confirm()` 确认；当前模型不显示删除按钮 |
| CSS 样式 | 新增 `.model-badges`、`.model-badge.*`、`、`.model-btn-*` 等样式 |

---

## 端到端验证结果

| 操作 | 结果 |
|------|------|
| `GET /api/whisper/models` | 正确返回每个模型的 `is_downloaded` 状态 |
| `POST /api/whisper/download/tiny` | 触发下载，进度轮询正常，`is_downloaded=True` |
| `DELETE /api/whisper/models/tiny` | 成功删除缓存目录，`is_downloaded=False` |
| `DELETE /api/whisper/models/turbo` | 返回 409 + `"Cannot delete the currently active model"` |
| `DELETE /api/whisper/models/small`（未下载） | 返回 `"Model files not found"` |
| Vite 生产构建 | 21 modules, 2.55s ✅ |

---

## 关键 Bug 修复
`_model_downloaded()` 原实现只检查 `%LOCALAPPDATA%\huggingface\hub`，但本机缓存实际在 `~/.cache/huggingface/hub`。
修复：同时检查多个候选路径（XDG `~/.cache/` + Windows `LOCALAPPDATA` + macOS `~/Library/Caches/`）。
