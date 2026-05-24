# 第二阶段报告：逐模块深度缺陷扫描

## 前言

本阶段严格按"最小干预"原则执行：只扫描记录、只报告不修改、在阶段边界暂停确认。每个缺陷标注：
- **P0**：运行即崩溃/数据损坏；**P1**：主要功能故障/生产阻断；**P2**：次要功能/性能/体验问题；**P3**：优化建议

---

## 模块一：src/api_server.py（84KB Flame Monolith）

### P0 — 运行即崩溃

| ID | 位置 | 缺陷 | 影响 |
|----|------|------|------|
| P0-1 | `/api/merge` (L1251附近) | `cmd` 中使用 `-preset, preset` 但 **`preset` 变量从未在此函数定义** | 任何调用 `/api/merge` 的请求立即抛出 `NameError`，服务 500 |
| P0-2 | `_do_merge_all` 结束清理 | `os.remove(concat_path)` 在 `use_unify=True` 路径下 **`concat_path` 未定义** | unify模式下的合并完成后清理环节 `NameError`，静默吞掉（外有 try/except 但不可见） |

### P1 — 主功能阻断

| ID | 位置 | 缺陷 | 影响 |
|----|------|------|------|
| P1-1 | `_do_merge_all` 进度估计 | `int(elapsed_since_start / 200.0 * 50)` 硬编码假设 `veryfast` 编码在 200s 内完成 | 大型文件/非veryfast预设下进度条长期钉在40-50%死亡区间 |
| P1-2 | `/api/whisper/reset` | 直接覆写 `wm._download_state` 但 `wm` 只在 try 块内 import | 模块导入失败时静默吞掉+脏状态残留 |
| P1-3 | `/api/llm/sort` Phase 3 | 回退到文件名排序时 LLM 未匹配的文件被 `append` 到末尾而不保持原始相对顺序 | AI排序结果不可预测 |
| P1-4 | `/api/llm/test` | 等待 OpenAI client 没有超时兜底 — `timeout=15` 只作用于 HTTP 但 DNS 解析/握手无超时 | UI 卡住至浏览器默认 timeout（~60s） |

### P2 — 次要功能缺陷

| ID | 位置 | 缺陷 | 影响 |
|----|------|------|------|
| P2-1 | concat list 路径 | `f"file '{vf}'"` 用单引号括路径——含单引号的文件名导致 ffmpeg concat 解析错误 | 罕见场景，但无错误提示 |
| P2-2 | `_do_merge_all` 作业状态 | `JOBS[job_id].update({...})` 覆盖 `created` 时间戳 | 进度状态不显示作业开始时间 |
| P2-3 | `/api/transcribe-text` | pyannote pipeline 导入失败时 `role_available=False` 但 `speaker_groups=None` → 走 fallback → 实际看起来正常，无用户提示 | 用户不知晓角色检测失效 |
| P2-4 | `CHECK_REQ_LOG` | 请求日志无限增长（无截断/轮转） | 内存泄漏，长期运行服务逐渐卡顿 |
| P2-5 | `_run_cmd` 超时逻辑 | `subprocess.run(timeout=N)` 抛出 `TimeoutExpired` 时 **子进程未 kill** | 孤儿进程累积，内存泄漏 |
| P2-6 | `/api/check-video-specs` | `r_frame_rate` 解析 `try/except` 宽容度太高（`int(den)==0` 返回 `0.0` 而非标记异常） | 损坏视频无报错 |
| P2-7 | GPU 参数固化 | CUDA状态只有 `/api/cuda/switch` 而无持久化 | 每次服务重启需重新设置 GPU |

### P3 — 优化建议

| ID | 缺陷 | 建议 |
|----|------|------|
| P3-1 | `port` 默认5000与 `config.yaml` 中的 `8787` 不一致 | 统一或从config读取 |
| P3-2 | `OUTPUT_DIR` 硬编码项目根下的 `output/` | 用户可选输出目录 |
| P3-3 | `_kill_tree` 仅 Windows 实现 | Linux/macOS 补全 |
| P3-4 | jsonify 响应无 gzip 压缩 | 大响应加 gzip |

---

## 模块二：ui/electron/main.js + preload.js

### P1 — 主功能隐患

| ID | 缺陷 | 影响 |
|----|------|------|
| P1-5 | **API非就绪竞态**：`startApiServer()` 中 `pythonProcess.on('exit', ...)` 注册后立即 `createWindow()` — 不等 Flask 就绪 | 前端可能比 API 先启动，初始 health-check 失败后小白用户不知如何重试 |
| P1-6 | **Python二进制路径**：`getPythonBinary()` 只查 `tools/python/python.exe`，不存在则 fallback 找系统 PATH — 但无错误提示差异 | 打包分发时未预灌Python的用户直接黑屏 |

### P2

| ID | 缺陷 | 影响 |
|----|------|------|
| P2-8 | **窗口状态**：`win.minWidth/minHeight` 写死 960×640 — 4K显示器上窗口过小 | 高分屏被挤压 |
| P2-9 | **窗口恢复**：无 `saveWindowState/restoreWindowState` | 每次启动复位到默认位置 |
| P2-10 | **preload 种类**：`contextBridge` 暴露方式正确但无 `contextIsolation` 显式验证 | 未开启时静默安全风险 |
| P2-11 | **GPU参数加载**：无持久化，`gpuArgs` 每次重启初始化 | 用户每次手动重设 |

### P3

| ID | 缺陷 |
|----|------|
| P3-5 | `createWindow` resize 事件中 `win.webContents.send('resize', ...)` 在 `did-finish-load` 前可能被忽略 |
| P3-6 | 无 `before-quit` 清理 IPC handlers |

---

## 模块三：ui/src/components/FileSourceCard.vue（35KB）

### P1

| ID | 缺陷 | 影响 |
|----|------|------|
| P1-7 | **AI排序默认 fallback**：LLM api-key 未配置时静默失败，不提示用户 | 用户以为AI排序运行中但实际只做了文件名排序 |
| P1-8 | **本地视频添加**：`addFiles` 中自动 hash+meta 绑定无加载状态 — 连续快速添加多批文件会触发多次API调用，无batching | 请求风暴 + 响应冲突 |

### P2

| ID | 缺陷 | 影响 |
|----|------|------|
| P2-12 | **拖放内部排序**：`onSortDrop` 处理 `fromIdx` 单元素—多选拖动不支持 | 多选拖放失效 |
| P2-13 | **fileMetaLine** 响应式计算：`metaData.value[p]` 可在大量文件时触发 N 次响应式计算 | 50+文件时首屏渲染卡顿 |
| P2-14 | **tooltip 延迟关闭**：`setTimeout(hideTooltip, 2000)` 使用 `tooltipTimer`— 在文件快速划过时旧 timer 被覆盖，tooltip 闪烁 |
| P2-15 | **缩略图**：`thumbData` 在组件卸载时不清除 | 内存泄漏 |

### P3

| ID | 缺陷 |
|----|------|
| P3-7 | autoSort 5 种模式全在前端实现，去重检测和后端不一致 |
| P3-8 | `extractFileDate` 的正则对 `2026_05_17` 不匹配（缺 `_` 分隔符模式） |

---

## 模块四：Python Lib 库层

### hash_store.py
| ID | 级别 | 缺陷 |
|----|------|------|
| P2-16 | P2 | `HASHES_FILE` 路径推算固定 `PROJECT_ROOT / 'data' / 'hashes.json'` — 便携版场景下应可配置 |
| P3-9 | P3 | `save_hashes` 直接在文件系统写 JSON — 无备份/无原子写入 |

### meta_bindings.py
| ID | 级别 | 缺陷 |
|----|------|------|
| P2-17 | P2 | `get_by_hash` 和 `get_by_file` 直接线性扫描 `BINDINGS` — O(n) 遍历 JSON 列表 |
| P3-10 | P3 | `entry_id` 用 `uuid4()` — 冲突概率极低但理论上非零 |

### whisper_manager.py
| ID | 级别 | 缺陷 |
|----|------|------|
| P2-18 | P2 | 模型下载使用 `faster-whisper` 内置下载器，无断点续传 — 大模型如 large-v3 (3.1GB) 中断后需重新下载 |
| P2-19 | P2 | `switch_model` 不检查 CUDA 是否可用—用户在CPU模式切换 large-v3 会 OOM |
| P3-11 | P3 | `CONFIG_FILE` 推算路径 `Path(__file__).parent.parent / 'whisper_config.json'` — 便携版场景需验证 |

### ffprobe_reader.py
| ID | 级别 | 缺陷 |
|----|------|------|
| P3-12 | P3 | `run_ffprobe` 用 `timeout=30` — 大文件可能超时 |
| P3-13 | P3 | `check_concat_compatible` 未校验音频编码格式差别 |

### llm_client.py
| ID | 级别 | 缺陷 |
|----|------|------|
| P2-20 | P2 | `get_client` 无连接池 — 并发调用共享同一个 client 可能导致连接泄漏 |
| P3-14 | P3 | 无 streaming 模式 — LLM 长时间运行无进展报告 |

### voice_extractor.py
| ID | 级别 | 缺陷 |
|----|------|------|
| P2-21 | P2 | denoise 路径：`arnndn` 依赖不存在的 `tools/rnnoise-models/cb.rnnn` — 总是跳转到 `afftdn` fallback |
| P3-15 | P3 | `batch_extract` 无进度回调 — 前端轮询时无中间状态 |

### smart_sorter.py
| ID | 级别 | 缺陷 |
|----|------|------|
| P3-16 | P3 | `enrich_with_duration()` 逐个 ffprobe — 单线程串行，70+ 文件需要 ~3 分钟 |

---

## 模块五：打包/部署脚本链

| ID | 级别 | 文件 | 缺陷 |
|----|------|------|------|
| P2-22 | P2 | `build_sfx.ps1` | `$sfxStub` 硬编码 `C:\Program Files\7-Zip\7z.sfx` — 非标准安装位置或非Windows平台不可用 |
| P2-23 | P2 | `portable_start.bat` | 中文提示全部乱码（GBK 编码但 cmd 运行在 UTF-8 时 chcp 65001 只对子进程生效） |
| P2-24 | P2 | `portable_start.bat` | `start /B "" "%PYTHON_VENV%" "src\api_server.py"` — 后台启动无法追踪进程，也无法优雅关闭 |
| P2-25 | P2 | `sfx-config.txt` | 版本号写死 `2.0.0` — 构建脚本不自动更新 |
| P3-17 | P3 | `build_portable.ps1` | 复制 `config.yaml.example` → `config.yaml` — 用户的旧配置被覆盖 |
| P3-18 | P3 | `install_ffmpeg.ps1` | 未读取（但 api_server 调用时无错误处理） |
| P3-19 | P3 | `build_portable.ps1` | `Compress-Archive` 不保留空目录 |

---

## 跨模块架构级问题

| ID | 级别 | 缺陷 | 影响 | 建议 |
|----|------|------|------|------|
| X-1 | P1 | **无真正错误处理协议**：前端`try/catch`+`message.error()` vs 后端 `Exception→500`—两者不统一 | API失败时前端看到"未知错误"，无诊断信息 | 定义 API Error 标准格式 `{ok:false, error:{code,msg,detail}}` |
| X-2 | P1 | **配置分裂**：config.yaml 中的 8787 端口 vs api_server 中的 5000 vs main.js 中的 5000 | 三处端口不一致，打包后用户修改任何一处都不可用 | 单一配置源 |
| X-3 | P2 | **状态同步断裂**：Pinia（localStorage）、meta_bindings.json、hashes.json、RECORDS — 四个数据源无一致性协议 | 文本文档被外部修改后UI不自动刷新 | 版本号 + poll 刷新 |
| X-4 | P2 | **错误提示链断裂**：`_run_cmd → subprocess → stderr` — stderr 中的中文错误在 jsonify 时可能出现编码问题 | Windows GBK 终端下的错误信息在 API 响应中乱码 | 解码时 `errors='replace'` |
| X-5 | P2 | **无版本迁移逻辑**：如果 data/*.json 结构变更，旧文件直接解析失败 | 版本升级后用户数据不可用 | 加 schema version + migration |

---

## 统计汇总

| 级别 | 数量 | 分布 |
|------|------|------|
| P0 | 2 | api_server.py 中的变量未定义 |
| P1 | 8 | 遍布 api_server + main.js + FileSourceCard |
| P2 | 17 | 广泛分部在全部5个子系统 |
| P3 | 19 | 包+优化 |

**总计：46 项缺陷**

---

## 建议的第三阶段修复路线图

修复策略：先修 P0（让程序可运行）→ P1（让功能完整）→ P2（体验问题）→ P3（优化）

### 第三阶段分步：

1. **Step 1**：修 P0-1 + P0-2（api_server 变量修复）
2. **Step 2**：修 X-2 配置归一+端口统一（config.yaml → api_server）
3. **Step 3**：修 P1-1 ~ P1-8 按影响范围排序（主逻辑功能修复）
4. **Step 4**：修 X-1 统一错误协议

**每个 Step 结束后暂停确认**

---

*扫描完成：2026-05-19 23:15*