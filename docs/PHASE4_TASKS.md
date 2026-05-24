# Phase 4 TASKS — 任务分解

| # | 任务 | 依赖 | 文件 | 预估改动行数 |
|---|------|------|------|------------|
| T1 | 创建 `src/lib/db.py` 核心模块 | 无 | db.py | ~120 行 |
| T2 | 改造 `hash_store.py` 使用 db | T1 | hash_store.py | ~30 行 |
| T3 | 改造 `meta_bindings.py` 使用 db | T1 | meta_bindings.py | ~30 行 |
| T4 | 改造 `api_server.py` RECORDS+JOBS | T1 | api_server.py | ~40 行 |
| T5 | 迁移脚本 + 首次运行自动导入 | T1-T4 | db.py (migrate_from_json) | ~50 行 |
| T6 | 验证：哈希去重、元数据复用、任务持久化 | T5 | 全链路测试 | — |

**执行模式**：单 Agent 串行（T1→T2→T3→T4→T5→T6），无并行依赖。

**总预估**：~300 行新代码，改 4 个文件，零新依赖。

---

*生成时间: 2026-05-20 01:30*