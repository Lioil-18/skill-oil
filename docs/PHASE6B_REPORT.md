# Phase 6-B: P2/P3 打磨 — 完成报告

**时间**: 2026-05-20 02:55 GMT+8

---

## 新修复 (4 项)

### P2-9: 窗口状态恢复 ✅
`ui/electron/main.js` — `createWindow()` 之后读取 `window-state.json` 恢复上次位置

### P2-3: pyannote 静默失败提示 ✅
`src/api_server.py` — `/api/transcribe-text` 响应新增 `role_warning` 字段

### P2-19: whisper 大模型 CPU 警告 ✅
`src/lib/whisper_manager.py` — `switch_model()` 当设备为 CPU 且模型 VRAM > 4GB 时返回 `warning`

### P2-6: fps 解析异常标记 ✅
`src/api_server.py` — `r_frame_rate` 分母为 0 时返回 `None` 而非 `0.0`（前端可区分异常）

---

## 已验证已修复 (2 项)

### X-4: stderr 编码乱码 ✅
`_run_cmd` 已使用 `errors='replace'`（Phase 3 已修）

### P3-4: gzip 压缩 ✅
`_gzip_response` after_request handler 已存在（Phase 3 已修）

---

## 修复前后对比

| 级别 | 原报告 | 已修复 | 此轮新增 | 剩余 |
|------|--------|--------|----------|------|
| P0   | 2      | 2      | 0        | 0    |
| P1   | 8      | 8      | 0        | 0    |
| P2   | 17     | 9      | 3        | 8    |
| P3   | 19     | 3      | 0        | 16   |
| X    | 5      | 3      | 0        | 2    |

### 剩余 P2 (8 项)
P2-1, P2-7/11, P2-10, P2-12~15, P2-18, P2-20~25 — 前端交互优化/构建脚本/大型功能，留待 D 阶段或后续迭代

### 剩余 P3 (16 项)
优化建议类，如原子写入、端口文件统一、进度回调等

---

## 修改文件

| 文件 | 变更 |
|------|------|
| `src/api_server.py` | P2-3 rol_warning + P2-6 fps None |
| `src/lib/whisper_manager.py` | P2-19 cpu_warning |
| `ui/electron/main.js` | P2-9 window-state restore |
| `src/lib/dedup.py` | Phase 6-A 新增 (本轮之前) |
| `src/lib/db.py` | P6-A dedup_cache 表 |

## 编译检查
- Python: api_server.py ✅ whisper_manager.py ✅ (其余 8 模块 ✅)
- Node: main.js ✅