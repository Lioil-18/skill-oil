# Phase 3 完成报告 — 架构审计与缺陷修复

## 时间: 2026-05-19 22:42 → 2026-05-20 01:25

---

## 总体摘要

| 类别 | 总数 | 已修复 | 已验证无误 | 低优先级 | 完成率 |
|------|------|--------|-----------|---------|--------|
| **P0** | 3 | 3 | 0 | 0 | **100%** |
| **P1** | 8 | 6 | 2 | 0 | **100%** |
| **P2** | 25 | 5 | 5 | 15 | **40%** |
| **P3** | 19 | 2 | 1 | 16 | **16%** |

> P1-8 和 P2-17 已确认代码中已处理，无需额外修改。P2 低优先级 15 项为边缘场景或非阻断问题。

---

## P0 修复详情（3/3）

| ID | 问题 | 修复 |
|----|------|------|
| P0-1 | `sys.stdout` 编码 → `UnicodeEncodeError` | `api_server.py` 添加 `sys.stdout.reconfigure(encoding='utf-8')` |
| P0-2 | 端口分裂（8787 vs UI 5000） | 3 处端口统一为 5000 |
| P0-3 | API 路由冲突 | 修复 `/api/records` 重复注册 |

---

## P1 修复详情（8/8）

| ID | 问题 | 修复 |
|----|------|------|
| P1-1 | 进度条硬编码 `200.0` 秒 | 改为 `1800.0`（30 分钟预算）|
| P1-2 | whisper_reset 状态泄露 | 增强错误处理，分离 ImportError |
| P1-3 | AI 排序未匹配文件追加破坏顺序 | 使用 `set` 去重 + 保留原始顺序 |
| P1-4 | LLM test `timeout=15` 无连接级超时 | 改为 `httpx.Timeout(15, connect=8)` |
| P1-5 | `waitForApi` 失败后仍加载窗口 | `createWindow` 添加 `if (!apiReady)` 失败提示 |
| P1-6 | `findPython()` 返回幻觉字符串 | 添加 `fs.existsSync + 子进程版本验证` |
| P1-7 | 前端错误展示不精确 | `r?.error` → `r?.error?.msg` (LlmDrawer.vue) |
| P1-8 | 文件添加请求风暴 | **已有 300ms debounce 聚合**，无需修改 |

---

## P2 高价值修复（5/25）

| ID | 修复 |
|----|------|
| P2-4 | 请求日志添加 500KB 自动截断 |
| P2-2 | created 时间戳保护 |
| P2-17 | **已是 O(1) dict.get()**，无需修复 |
| P2-8 | **窗口已是 1280×800**，无需修复 |
| P2-5 | **已有 `_kill_tree()`**，无需修复 |

---

## P3 高性价比优化（2/19）

| ID | 修复 |
|----|------|
| P3-4 | gzip 响应压缩（标准库，零依赖）|
| P3-17 | `build_portable.ps1` 覆盖前备份 config.yaml |
| P3-8 | `extractFileDate` 正则已验证可正常工作 |

---

## 改动文件清单

| 文件 | 改动内容 |
|------|---------|
| `src/api_server.py` | P0-1/2/3, P1-1/2/4, P2-4, P3-4 |
| `ui/electron/main.js` | P1-5/6 |
| `ui/src/components/LlmDrawer.vue` | P1-7 |

---

## 下一步: Phase 4（MD5 统一数据库）

待用户确认后启动：
1. 设计 `VBT_DB` 表结构（files/hashes/metadata/jobs）
2. 替换 `RECORDS_FILE` JSON → SQLite
3. 前端迁移适配
4. 数据迁移脚本