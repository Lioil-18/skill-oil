# Phase 3 — 缺陷分类与优先级排序 + 修复路线图

日期: 2026-05-20 | 复核人: QClaw | 项目: Video Batch Toolkit

---

## 1. 缺陷全景

合并 Phase 1 + Phase 2 = **37 项缺陷**，分布如下：

| 级别 | 数量 | 占比 |
|------|------|------|
| P0 — 崩溃/安全 | 4 | 10.8% |
| P1 — 功能阻断 | 5 | 13.5% |
| P2 — 体验缺陷 | 10 | 27.0% |
| P3 — 优化建议 | 18 | 48.6% |

---

## 2. 分类矩阵

按 `影响域 × 修复复杂度` 交叉分类：

### 2.1 安全类 (1项)

| # | ID | 级别 | 描述 | 文件 |
|---|-----|------|------|------|
| S1 | — | **P0** | config.yaml 明文泄露 DeepSeek API Key `sk-345f2d48...`，Release ZIP 也包含 | config.yaml |

### 2.2 崩溃/运行时错误 (3项)

| # | ID | 级别 | 描述 | 文件 |
|---|-----|------|------|------|
| C1 | AP-1 | **P0** | `_do_merge_all` unify 路径 NameError (concat_path 在 if 块内定义，清理在块外) | api_server.py:2364/2414 |
| C2 | DP-1 | **P1** | diarization CUDA 路径 NameError (torch 未导入) | diarization_pipeline.py:88 |
| C3 | — | **P0** | config_manager.py DEFAULTS 浅拷贝污染 (`dict(DEFAULTS)` → `_deep_merge` 修改了全局常量) | config_manager.py |

### 2.3 配置/数据一致性 (5项)

| # | ID | 级别 | 描述 | 文件 |
|---|-----|------|------|------|
| D1 | — | **P1** | PortCard 改端口后 `window.reload()` 只重载前端，不重启 Flask → 端口实际不变 | api_server.py / main.js |
| D2 | — | **P1** | main.js `getApiPort()` 仍读旧 config.yaml 而非 user_config.json | main.js |
| D3 | LL-1 | **P2** | LlmDrawer onReset 清空表单后调用 saveToStore → 空配置覆盖已保存配置 | LlmDrawer.vue |
| D4 | HS-1 | **P2** | hash_store.py `associate()` 字段名依赖脆弱 | hash_store.py |
| D5 | ID-2 | **P3** | install_deps.ps1 从 config.yaml.example 复制，项目已迁移到 user_config.json | install_deps.ps1 |

### 2.4 构建/部署 (4项)

| # | ID | 级别 | 描述 | 文件 |
|---|-----|------|------|------|
| B1 | — | **P0** | build_sfx.ps1 硬编码绝对路径 `C:\Users\36434\...` 无法在其他机器构建 | build_sfx.ps1 |
| B2 | — | **P1** | NSIS installer.nsi GBK 编码 → 中文快捷方式名称乱码 | installer.nsi |
| B3 | — | **P2** | 便携版不含 Python/Node.js，非真"开箱即用" | portable_start.bat |
| B4 | ID-1 | **P2** | install_deps.ps1 dot-source 执行时路径计算崩溃 | install_deps.ps1 |

### 2.5 发布/分发 (3项)

| # | ID | 级别 | 描述 | 文件 |
|---|-----|------|------|------|
| R1 | — | **P2** | GitHub 终端部署脚本完全缺失（三种分发方式之一） | — |
| R2 | — | **P2** | Release ZIP 包含已废弃的 config.yaml (API Key 泄露) | — |
| R3 | — | **P2** | 无 electron-builder 配置 | — |

### 2.6 功能缺失 (3项)

| # | ID | 级别 | 描述 | 文件 |
|---|-----|------|------|------|
| F1 | FF-1 | **P2** | FfmpegDrawer 手动指定 FFmpeg 路径功能未实现 | FfmpegDrawer.vue |
| F2 | M-1 | **P2** | MergeTab reset() 与 executeMerge() 竞态读取 mergeResult | MergeTab.vue |
| F3 | S-1 | **P2** | SubtitleTab extractSubtitles 第二个参数 false 含义不明 | SubtitleTab.vue |

### 2.7 P3 优化项 (18项)

按影响文件分组的 P3 缺陷：

**前端组件 (8项):**
| # | ID | 描述 | 文件 |
|---|-----|------|------|
| O1 | A-1 | App.vue openSettings 调试 console.log 残留 | App.vue |
| O2 | A-2 | App.vue copyLogs/saveLogs 无用户反馈 | App.vue |
| O3 | LL-2 | LlmDrawer watch(show) 每次打开自动测试无防抖 | LlmDrawer.vue |
| O4 | W-1 | WhisperDrawer 下载确认重试 4.8s 不够 | WhisperDrawer.vue |
| O5 | W-2 | WhisperDrawer onDelete 使用原生 confirm | WhisperDrawer.vue |
| O6 | M-2 | MergeTab unifyResolution/dedupCheck 刷新丢失 | MergeTab.vue |
| O7 | FF-3 | FfmpegDrawer 安装无进度轮询 | FfmpegDrawer.vue |
| O8 | FF-2 | FfmpegDrawer onReset 只 load() 不执行实际重置 | FfmpegDrawer.vue |

**后端 (5项):**
| # | ID | 描述 | 文件 |
|---|-----|------|------|
| O9 | AP-4 | RECORDS_FILE 死代码 (SQLite 迁移后不再写入) | api_server.py |
| O10 | AP-5 | 两套合并逻辑共存 (/api/merge + /api/merge-all) | api_server.py |
| O11 | AP-6 | JOB_PROCESSES 可能残留已完成 job_id | api_server.py |
| O12 | FFP-2 | ffprobe_reader 裸命令无路径解析 | ffprobe_reader.py |
| O13 | HS-2 | compute_and_store_batch 每文件新连接性能差 | hash_store.py |

**打包/部署 (3项):**
| # | ID | 描述 | 文件 |
|---|-----|------|------|
| O14 | DC-2 | requirements.txt 硬编码内联 vs 实际文件不同步 | install_deps.ps1 |
| O15 | E-1 | 30 分钟硬编码超时无恢复 | api_server.py |
| O16 | E-4 | JOBS 字典无并发上限 | api_server.py |

**跨平台 (2项):**
| # | ID | 描述 | 文件 |
|---|-----|------|------|
| O17 | PM-1 | prompt_manager create_template --edit 使用 notepad (纯 Windows) | prompt_manager.py |
| O18 | A-3 | CSS mask-image 非 Chromium 不兼容 | App.vue |

---

## 3. 依赖关系分析

```
S1 (API Key泄露)
  └─→ R2 (Release ZIP 含 config.yaml) ← 同根修复
      └─→ R1 (GitHub 部署脚本) ← 新建产物

B1 (SFX 硬编码路径)
  └─→ B2 (NSIS GBK) ← 同领域，可并行
      └─→ R3 (electron-builder) ← 新增能力

C1 (merge unify NameError) → 独立，无依赖
C2 (CUDA torch NameError) → 独立，无依赖
C3 (config_manager 浅拷贝) → 独立，无依赖

D1 (端口不重启) ─ 相互关联
D2 (端口读错配置) ─ 同文件修改 main.js + api_server.py

F1 (FFmpeg路径未实现) → 依赖 FF-2/FF-3 同组件修复
```

---

## 4. 修复路线图 (4 阶段)

### 🔴 Stage 1: 致命修复 (P0 全量 + P1 核心)

**预计改动**: 5 文件，~60 行，15 分钟

| 顺序 | ID | 修复内容 | 文件 |
|------|-----|------|------|
| S1-1 | C1 (P0) | `_do_merge_all` 将 `concat_path` 定义上提到 `if/else` 之前，统一清理逻辑 | api_server.py |
| S1-2 | C3 (P0) | config_manager.py `DEFAULTS` 改用 `copy.deepcopy()` 替代 `dict()` | config_manager.py |
| S1-3 | S1 (P0) | 删除 config.yaml 中真实 API Key 行，替换为 `your-api-key-here` | config.yaml |
| S1-4 | C2 (P1) | diarization_pipeline.py 将 `torch` import 提前到函数顶部 `try/except ImportError`，device='cuda' 时可用 | diarization_pipeline.py |
| S1-5 | D1+D2 (P1) | main.js `getApiPort()` 改为读 user_config.json；改端口后重启 Flask 进程发送 SIGTERM→新 spawn | main.js + api_server.py |

**验收**: Python 编译通过 + Node `--check` 通过 + 手动验证 unify 路径不再 NameError

---

### 🟡 Stage 2: 功能修复 (P1 剩余 + P2 核心)

**预计改动**: 6 文件，~80 行，25 分钟

| 顺序 | ID | 修复内容 | 文件 |
|------|-----|------|------|
| S2-1 | F1 (P2) | FfmpegDrawer 实现手动路径选择：onSelectPath → 写入 user_config.json + 更新本地状态 | FfmpegDrawer.vue |
| S2-2 | D3 (P2) | LlmDrawer onReset 改为 `saveToStore()` 前先 `syncFromStore()` 恢复原值，提供确认弹窗 | LlmDrawer.vue |
| S2-3 | M-1 (P2) | MergeTab executeMerge 中 `merge.reset()` 调用移到最后，或 `reset()` 不清空 `mergeResult` | MergeTab.vue |
| S2-4 | S-1 (P2) | SubtitleTab 第二个参数添加注释说明含义，或改为命名参数 | SubtitleTab.vue |
| S2-5 | B2 (P1) | installer.nsi 文件 BOM 标记为 UTF-8，重写中文字符串为 Unicode 转义或 UTF-8 编码 | installer.nsi |
| S2-6 | HS-1 (P2) | hash_store.py `associate()` 对 `json.loads` 添加 try/except + 日志，容错字段名变更 | hash_store.py |

**验收**: 各组件交互逻辑手动走通

---

### 🟢 Stage 3: 构建/部署修复 (P0/P2 构建类 + P3 清理)

**预计改动**: 5 文件，~60 行，20 分钟

| 顺序 | ID | 修复内容 | 文件 |
|------|-----|------|------|
| S3-1 | B1 (P0) | build_sfx.ps1 中 `$Root` 改为 `$PSScriptRoot`，路径自动计算 | build_sfx.ps1 |
| S3-2 | R2 (P2) | build_sfx.ps1 构建时排除 config.yaml；Release ZIP 不含废弃配置 | build_sfx.ps1 |
| S3-3 | ID-1 (P2) | install_deps.ps1 `$PROJECT_ROOT` 改用 `Split-Path -Parent (Get-Command $MyInvocation.MyCommand).Path` | install_deps.ps1 |
| S3-4 | O9 (P3) | api_server.py 删除 `RECORDS_FILE` 变量和 `_migrate_records_to_data()` (已无引用) | api_server.py |
| S3-5 | O1+O2 (P3) | App.vue 删除 console.log 调试语句 + 日志操作加 message toast | App.vue |

**验收**: 构建脚本 -DryRun 模式不报错

---

### 🔵 Stage 4: P3 批量优化 (可选、低风险)

**预计改动**: 8 文件，~50 行，15 分钟

| 顺序 | ID | 修复内容 | 文件 |
|------|-----|------|------|
| S4-1 | O3 | LlmDrawer 添加防抖: watch(show) 中 `onTest()` 前设置 300ms setTimeout | LlmDrawer.vue |
| S4-2 | O5 | WhisperDrawer onDelete 改用 Naive UI `useDialog` 替代原生 confirm | WhisperDrawer.vue |
| S4-3 | O12 | ffprobe_reader.py `run_ffprobe` 改用 `_ffmpeg_bin('ffprobe')` 替代裸命令 | ffprobe_reader.py |
| S4-4 | O13 | hash_store.py `compute_and_store_batch` 复用单个 db 连接 | hash_store.py |
| S4-5 | O17 | prompt_manager.py `--edit` 改用 `import webbrowser` 或 `subprocess` 打开默认编辑器 | prompt_manager.py |
| S4-6 | O15 | api_server.py merge-all 超时时间改为从 data 字段读取 `timeout`，默认 1800 | api_server.py |
| S4-7 | O8+O7 | FfmpegDrawer onReset 实现实际重置 + install 加进度轮询 | FfmpegDrawer.vue |
| S4-8 | O4 | WhisperDrawer 确认下载重试从 8×600ms → 12×1000ms (12s) | WhisperDrawer.vue |

**验收**: Python 编译 + Node check + 快速冒烟

---

## 5. 延后项 (本次不修)

| # | ID | 描述 | 原因 |
|---|-----|------|------|
| — | B3 (P2) | 便携版不含 Python/Node | 需 PyInstaller 打包，属于大工程 Phase 2D |
| — | R1 (P2) | GitHub 终端部署脚本 | 新产物，需单独设计 |
| — | R3 (P2) | electron-builder 配置 | 新能力，需测试完整分发链 |
| — | E-1 | 30 分钟超时恢复 | 需新增超时恢复机制，复杂度高 |
| — | E-4 | 并发控制 | 需队列系统，改动大 |
| — | AP-5 | 两套合并逻辑共存 | 需统一 `/api/merge` 和 `/api/merge-all`，业务逻辑变更 |
| — | O16 | JOBS 无上限 | 需全量 job 生命周期审计 |

---

## 6. 修复后预期状态

| 级别 | 修复前 | Stage 1 | Stage 2 | Stage 3 | Stage 4 |
|------|--------|---------|---------|---------|---------|
| P0 | 4 | 1→0 | — | 1→0 | — |
| P1 | 5 | 3→0 | 2→0 | — | — |
| P2 | 10 | — | 4→0 | 3→0 | — |
| P3 | 18 | — | — | 3→0 | 8→0 |

**Stage 4 完成后**: P0=0, P1=0, P2=3 (延后), P3=7 (延后)

---

## 7. 快速决策

| 问题 | 建议 |
|------|------|
| S1-3 config.yaml API Key | 替换占位符 `your-api-key-here`。Release ZIP 中 exclude |
| B2 NSIS 编码 | 文件声明 UTF-8 BOM + 中文全部改为 Unicode 转义 `\uXXXX`，Windows 全版本兼容 |
| C1 修复方式 | `concat_path = None` 声明在 if/else 前，清理改用 `if concat_path: os.remove(concat_path)` |
| D1+D2 修复方式 | main.js 读 `user_config.json`；后端 `/api/config` update port 后发信号给 `main.js` 重启 Flask |

---

*Phase 3 报告完成。等待用户确认，进入 Stage 1 修复执行。*