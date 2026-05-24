# Phase 1: 核心依赖架构精确映射报告

**阶段:** P1  
**日期:** 2026-05-24  
**评估对象:** Video Batch Toolkit v3.0.3  

---

## 1. 概述

本阶段对第零章定义的 7 条核心依赖链进行逐条代码映射，识别"用户意图 vs 代码实现"之间的所有差异（GAP）。审查了以下模块：

| 层级 | 文件 | 行数 | 重点 |
|------|------|------|------|
| 后端核心 | api_server.py | ~3340 | 40+端点、依赖链实现 |
| 数据层 | db.py | ~330 | 5表schema、WAL模式 |
| 去重引擎 | dedup.py | ~88 | pre_check/post_store缓存 |
| 文件哈希 | hash_store.py | ~220 | MD5+s关联存储 |
| 元数据绑定 | meta_bindings.py | ~220 | bind_meta/bind_batch |
| ffprobe读取 | ffprobe_reader.py | ~200 | 参数提取+创建时间 |
| LLM客户端 | llm_client.py | ~160 | 多提供商API |
| 智能排序 | smart_sorter.py | ~185 | natural_sort + pinyin |
| Prompt管理 | prompt_manager.py | ~160 | YAML模板系统 |
| Electron主进程 | ui/electron/main.js | ~380 | 端口/API桥/导入触发 |
| 前端桥 | ui/electron/preload.js | ~80 | 50+ IPC通道 |
| 合并页 | MergeTab.vue | ~1000 | 文件添加/去重/合并 |

---

## 2. 依赖链 #1：导入即元数据采集

### 2.1 用户意图
> 视频文件导入 VBT 时，**立即自动**采集 10 项元信息。

### 2.2 代码实现链路

```
用户操作 → dialog:select-video-files → merge.files 更新
  → Vue watch(sortOrder) → fetchMissingMeta()
    → window.vbt.api.metaBind({files: paths})
      → IPC → POST /api/meta/bind
        → bind_batch(files) [meta_bindings.py]
          → bind_meta(filepath)
            → compute_and_store() → files 表写入 MD5/SHA256/size
            → _extract_meta() → ffprobe → codec/width/height/fps/duration/...
            → metadata 表 INSERT (extra JSON)
        → 返回 {md5, entry_id}  ← ⚠️ 不返回完整元数据！
```

### 2.3 数据流向详细分析

**第1步：文件添加触发**

MergeTab.vue 通过 `FileSourceCard` 组件（内嵌在模板中）添加文件。文件列表存储在 Pinia store `merge.files` / `merge.sortOrder` 中。

**第2步：应答式元数据获取**

MergeTab.vue L543-569 `fetchMissingMeta()` 函数：
- 当 `merge.sortOrder` 变化时，Vue watcher 自动触发
- 对每个新文件检查 `specMetaCache` 是否已有缓存
- 对未缓存的，调用 `api.metaBind({files: paths})`
- **但只提取了 width/height/fps 三个字段用于分辨率检查用途！**

```javascript
// MergeTab.vue L562-564
specMetaCache.value.set(p, { 
  width: info.width || 0,    // ← 从 metaBind 响应提取
  height: info.height || 0, 
  fps: info.fps || 0 
})
```

**第3步：后端 API 响应截断**

api_server.py `meta_bind()` 端点 L~L+20：
```python
bound[fp] = {'md5': r['md5'], 'entry_id': r['entry']['id']}
```
只返回 `md5` 和 `entry_id`，**不返回** width/height/fps/duration/codec 等元数据。前端期望的 `info.width` 等字段在后端响应中根本不存在，会 fallback 到 `|| 0`。

### 2.4 元数据采集完整性对照

| 用户要求的元信息 | 代码是否采集 | 存储位置 | API是否返回 | 前端是否获取 |
|-----------------|------------|---------|------------|------------|
| MD5 | ✅ compute_and_store() | files.md5 | ✅ metaBind() | ⚠️ 仅存缓存 |
| SHA256 | ✅ compute_and_store() | files.sha256 | ❌ 不返回 | ❌ |
| 文件名 | ✅ os.path.basename() | metadata.extra | ❌ 不返回 | ✅ store已有 |
| 文件存储地址 | ✅ filepath | files.filepath | ❌ 不返回 | ✅ store已有 |
| 分辨率 (宽×高) | ✅ ffprobe → extract_params() | metadata.extra | ❌ metaBind不返回，checkVideoSpecs才返回 | ⚠️ 仅checkVideoSpecs |
| 帧率 | ✅ ffprobe → parse_frame_rate() | metadata.extra | ❌ metaBind不返回，checkVideoSpecs才返回 | ⚠️ 仅checkVideoSpecs |
| 文件大小 | ✅ os.path.getsize() | files.file_size | ❌ 不返回 | ❌ |
| 时长 | ✅ ffprobe → format.duration | metadata.extra | ❌ 不返回 | ❌ |
| 创建媒体日期 | ✅ _extract_creation_time() | metadata.extra | ❌ 不返回 | ❌ |
| 视频编码 | ✅ ffprobe → codec_name | metadata.extra | ❌ 不返回 | ❌ |
| 音频编码 | ✅ ffprobe → audio_codec | metadata.extra | ❌ 不返回 | ❌ |

### 2.5 GAP 分析

**🟡 GAP-1.1 (P1): 元数据采集中间截断**

后端 `bind_meta()` 采集了全部 10+ 项元数据并存入 DB，但 `/api/meta/bind` API 只返回 `{md5, entry_id}`。前端获取分辨率/帧率需要单独调用 `/api/check-video-specs`（重复 ffprobe）。**数据已采集但不可用。**

**🟡 GAP-1.2 (P2): 前端元数据缓存不完整**

MergeTab 的 `specMetaCache` 只缓存 width/height/fps，文件大小、时长、编码等信息从未被前端获取。

**🟡 GAP-1.3 (P3): 两次 ffprobe 调用**

`metaBind()` 内部已调用 ffprobe（通过 `_extract_meta()`），然后 `checkVideoSpecs()` 又调用一次 ffprobe。同一文件可能被 ffprobe 两次，浪费资源。

---

## 3. 依赖链 #2 / #4：MD5 去重链

### 3.1 用户意图

> MD5 一致的文件为完全重复。导入时自动执行去重。合并时可选择是否去重。

### 3.2 代码实现

**层1 — 导入时去重检测：❌ 非自动**

```javascript
// MergeTab.vue L697-699 — 仅在 startMerge() 中调用
const [dedupR, specR] = await Promise.allSettled([
  dedupCheck.value ? window.vbt?.api.detectDuplicates({ files: sortOrder }) : Promise.resolve(null),
  ...
])
```

关键发现：
- `detectDuplicates()` **只在点击"开始合并"时调用**
- 需要用户手动开启 `dedupCheck` 开关
- **导入文件时不会自动触发去重检测**
- 导入和去重之间存在时间差，期间用户可以添加/移除文件

**层2 — 处理时缓存去重：✅ 正确实现**

```python
# dedup.py pre_check()
md5 = _get_input_md5(filepath)
ph = _params_hash(params)
row = fetch_one('SELECT * FROM dedup_cache WHERE source_md5=? AND task_type=? AND params_hash=?', ...)
```

缓存键 `source_md5 + task_type + params_hash` 设计合理，参数隔离正确。

**去重判定逻辑：** `/api/detect-duplicates` 使用三级优先级：
1. MD5 匹配 → 自动判定重复（最高优先级）
2. 名称 + 大小 → ≥2项匹配
3. 时长 + 创建时间 + 编码器 → ≥2项匹配

返回 `duplicate_groups` 数组，每组列出重复文件的 index。

### 3.3 GAP 分析

**🔴 GAP-2.1 (P0): 去重非导入时自动执行**

用户明确要求"去重是视频文件导入程序时的优先自动执行"，但代码中 `detectDuplicates` 仅在合并前手动触发。这是用户意图与实现之间的根本性差异。

**🟡 GAP-2.2 (P2): 去重开关默认状态不明确**

`dedupCheck` 开关的初始值依赖 Naive UI `n-switch` 的默认值（通常为 false）。如果用户不知道需要手动开启，去重功能完全静默失效。

**🟢 GAP-2.3 (P3): 合并时"不去重"选项**

当前实现中，`dedupCheck = false` → 跳过 detectDuplicates → 所有文件参与合并。这与用户的"可选不去重"需求一致，但前端未明确告知用户"去重已关闭"。

---

## 4. 依赖链 #3：文案提取依赖音频提取

### 4.1 用户意图

> 提取文案依赖于提取音频的文件，本质上是先对视频文件提取音频文件，再从音频文件中提取文案文件。

### 4.2 代码实现

```python
# api_server.py /api/transcribe-text
def _ensure_transcription(vp):
    """Step 1: Look for existing audio in VBT_Output"""
    base = os.path.splitext(os.path.basename(vp))[0]
    for ext in ('.m4a', '.mp3'):
        ap = os.path.join(output_dir, f'{base}{ext}')  # ← 按文件名查找
        if os.path.isfile(ap): 
            # 找到已有音频，跳过提取
            break
    else:
        ap = None
    
    # Step 2: Auto-extract if no audio found
    if not ap:
        ap = _extract_audio_for_transcription(vp)  # ← FFmpeg提取
    
    # Step 3: Transcribe
    segments = whisper_manager.transcribe(ap, ...)
    
    # Step 4: Write .md + bind relations
```

**音频查找逻辑：** 按视频文件名在 VBT_Output 目录下查找同名 `.m4a`/`.mp3`：
- 找到 → 跳过提取步骤，直接转录
- 找不到 → 自动 FFmpeg 提取

**三向绑定：**
```python
# 音频绑定
compute_and_store(ap)
associate_multi(vp, ap, 'audio')     # 视频→音频

# 文本绑定  
save_text_content(tp, text_content, 'transcript', vp)
associate_multi(vp, tp, 'text')      # 视频→文本
```

### 4.3 GAP 分析

**🟢 GAP-3.1: 音频查找逻辑正确但非MD5精确**

音频查找使用**文件名匹配**（`{basename}.m4a`），而非 MD5 查找。如果用户重命名了音频文件，系统无法找到。这与用户期望的"通过MD5执行绑定"略有偏差——文件名匹配是辅助手段，MD5 绑定才是主路径。但当前实现中音频查找的优先级是"文件名找"→"提取"，dedup_cache 的 MD5 匹配仅在 pre_check/post_store 中生效。

**🟡 GAP-3.2 (P2): 音频与文案的文件关系不完整**

当前绑定了 video→audio 和 video→text，但**未绑定 audio→text**。三向关系中缺少音频→文案的直接关联。

**🟢 GAP-3.3: MD5绑定文件复用机制正确**

`dedup.py` 的 `pre_check()` 在 extract-audio 和 transcribe-text 的调用路径中正确插入。同一视频+相同参数 → 缓存命中 → 直接返回。参数变化时（如 m4a vs mp3）会产生不同的 params_hash，正确隔离。

---

## 5. 依赖链 #5：自动排序规则体系

### 5.1 用户意图

> 多个排序选项，每个有明确的规则和数据依赖。数据来源不包含提取的文案。

### 5.2 代码实现

**smart_sorter.py 当前实现的排序方法：**

| 方法 | 实现 | 数据依赖 |
|------|------|---------|
| 自然排序 | `natural_sort_key()` 4元组：(has_digits, numeric, pinyin, raw) | 文件名 |
| 目录扫描 | `scan_directory()` 文件夹分组 + 组内自然排序 | 目录路径 + 文件名 |

**缺失的排序选项（用户期望但未实现）：**

| 排序选项 | 代码状态 | 备注 |
|---------|---------|------|
| 时长排序 | smart_sorter.py 有 `get_duration()` 和 `enrich_with_duration()` 函数 | 但前端没有对应的UI选项 |
| 文件大小排序 | 无实现 | os.path.getsize() 随处可用但未暴露为排序选项 |
| 创建时间排序 | 无实现 | metadata表有数据但无排序端点 |
| 分辨率排序 | 无实现 | 需调用 ffprobe |

**前端排序选项（MergeTab.vue）：**
MergeTab 中有一个 `sortOrder` 响应式变量，但排序逻辑是通过 `smart_sorter.py` 的合并端点传参，前端没有独立的排序选择器 UI。

### 5.3 GAP 分析

**🔴 GAP-5.1 (P1): 排序选项严重不完整**

用户期望多个明确差异化的排序选项，但代码只实现了自然排序（文件名）和目录排序。缺少时长/文件大小/创建时间/分辨率排序。

**🟡 GAP-5.2 (P2): 排序UI缺失**

前端没有排序选项选择器。用户无法在前端可视化的选择"按时长排序"或"按文件大小排序"。

**🟢 GAP-5.3: 排序不依赖文案**

当前所有排序实现确实不包含文案数据，符合用户要求。

---

## 6. 依赖链 #6：AI 排序规则体系

### 6.1 用户意图

> AI 排序基于全部视频的元数据 + 提取的文案，一并交由 LLM 分析。需要优化后的提示词生成规则。

### 6.2 代码实现

```python
# api_server.py /api/llm/sort (L2465-2537)

# Phase 1: 音频提取 + 转录（每个视频）
for vp in files:
    ap, tp, txt = _ensure_transcription(vp)  # 音频→转录

# Phase 2: LLM分析
prompt = (
    '以下是多个视频文件的语音转录文案。请根据内容的叙事逻辑、时间线或语义关联，'
    '将它们重新排列为合理的观看顺序。\n'
    '只返回一个 JSON 数组，数组元素为对应的文件名（不含路径），不要返回任何其他文字。\n\n'
)
for vp, txt in texts.items():
    name = os.path.basename(vp)
    prompt += f'=== FILE: {name} ===\n{txt}\n\n'

response = call_llm(client, prompt, model,
    system_prompt='你是专业视频剪辑师。根据视频内容排序，只输出JSON数组。',
    temperature=0.3, max_tokens=2048)
```

### 6.3 数据输入对照

| 数据类型 | 用户期望 | 代码实现 | 差距 |
|---------|---------|---------|------|
| 文件名 | ✅ | ✅ 发送 | 一致 |
| 转录文案（内容） | ✅ | ✅ 发送 | 一致 |
| 视频时长 | ✅ | ❌ **未发送** | **遗漏** |
| 分辨率 | ✅ | ❌ **未发送** | **遗漏** |
| 文件大小 | ✅ | ❌ **未发送** | **遗漏** |
| 创建时间 | ✅ | ❌ **未发送** | **遗漏** |
| 视频编码 | ✅ | ❌ **未发送** | **遗漏** |
| 帧率 | ✅ | ❌ **未发送** | **遗漏** |

### 6.4 GAP 分析

**🔴 GAP-6.1 (P1): AI排序未包含视频元数据**

用户明确要求"全部视频的元数据+提取的文案"一并提交给 LLM，但当前实现只发送了文件名和文案。LLM 完全不知道每个视频的时长、分辨率、创建时间等信息，排序质量受限。

**🟡 GAP-6.2 (P2): System prompt 过于简单**

当前 prompt 只有一句话：`你是专业视频剪辑师。根据视频内容排序，只输出JSON数组。` 缺少具体的排序规则指导。例如：
- 应该先短后长还是按内容主题分组？
- 时间线连续性优先还是内容质量优先？
- 处理冲突时的优先级是什么？

**🟡 GAP-6.3 (P2): Prompt 模板不可定制**

虽然 `prompt_manager.py` 支持 YAML 模板系统，但 AI sort 的 prompt 是硬编码在 api_server.py 中的。用户无法自定义排序 prompt。

---

## 7. 依赖链 #7：全局文件关系固化

### 7.1 用户意图

> 所有从导入到生成到合并的全过程文件，都应基于 MD5 与文件生成路径建立固定的数据关系，且持久固化存储。

### 7.2 代码实现

**数据库五表 ER 关系：**

```
┌─ files ───────────────────┐
│ filepath (PK), md5,       │
│ sha256, source_type,      │
│ file_size, width, height, │
│ duration, ...              │
└──────┬────────────────────┘
       │ 1:N
       ▼
┌─ metadata ────────────────┐     ┌─ dedup_cache ─────────────┐
│ md5, filepath, audio_path,│     │ source_md5, task_type,    │
│ text_path, extra (JSON)    │     │ params_hash, output_path, │
└───────────────────────────┘     │ output_md5                │
                                  └───────────────────────────┘
┌─ file_relations ──────────┐     ┌─ text_content ────────────┐
│ source_md5, related_md5,  │     │ md5, text_path, content,  │
│ relation_type, created_at  │     │ content_type, source_md5  │
└───────────────────────────┘     └───────────────────────────┘

┌─ merge_sources ───────────┐
│ job_id, source_path,      │
│ source_md5, output_path,  │
│ output_md5                │
└───────────────────────────┘
```

**关系类型（实际写入）：**

| relation_type | 写入点 | 文件对 |
|---------------|--------|--------|
| 'audio' | transcribe-text | video → extracted audio |
| 'text' | transcribe-text | video → transcript .md |
| 'subtitle' | extract-subtitles | video → subtitle file |
| 'summary' | llm-summarize | video/text → summary |
| 'optimized' | llm-optimize | video/text → optimized text |
| 'source' | merge | ? → source files (需验证) |

### 7.3 关系完整性验证

**✅ 已正确实现：**
- 音频提取 → `associate_multi(vp, ap, 'audio')`
- 文案提取 → `associate_multi(vp, tp, 'text')` + `save_text_content()` 含 source_md5
- file_relations 表支持多对多（UNIQUE约束 source+related+type）
- 关系持久化在 SQLite WAL 模式中

**❓ 待验证：**
- 合并输出文件是否也写入了 merge_sources 表（job_id/output_md5/source_md5）？
- 合并输出文件是否建立了 file_relations（output → sources）？
- 文件被删除后，stale relations 是否有清理机制？

### 7.4 GAP 分析

**🟡 GAP-7.1 (P2): 合并输出文件的关系写入需验证**

`merge_sources` 表已定义但需确认合并完成时是否实际写入。合并输出文件与源文件的关系是"全生命周期文件关系"的关键最后一环。

**🟡 GAP-7.2 (P2): 文件删除无级联清理**

`dedup.py` 有 `flush_stale()` 清理输出文件不存在的缓存，但没有清理 file_relations 中已删除文件的记录。orphaned relations 会累积。

**🟢 GAP-7.3: 文件关系支持双向查询**

`get_related_multi()` 支持按 source_md5 查询所有类型的关系，且 `get_hashes()` 返回 `related_audio/related_text/related_source` 单值列。基本满足"基于 MD5 查询所有关联文件"的需求。

---

## 8. GAP 汇总

| 编号 | 严重性 | 依赖链 | 描述 | 影响 |
|------|--------|--------|------|------|
| **GAP-2.1** | 🔴 P0 | #2去重 | 去重非导入时自动执行，仅在合并前手动触发 | 用户可能完全不知道有重复文件 |
| **GAP-5.1** | 🔴 P1 | #5排序 | 排序选项严重不完整，缺少时长/大小/时间/分辨率排序 | 用户无法按元数据排序视频 |
| **GAP-6.1** | 🔴 P1 | #6 AI排序 | AI排序未包含视频元数据，只发文件名+文案 | LLM无法利用时长/分辨率等信息排序 |
| GAP-1.1 | 🟡 P1 | #1元数据 | metaBind API不返回完整元数据 | 数据和采集之间存在截断 |
| GAP-1.2 | 🟡 P2 | #1元数据 | 前端specMetaCache只缓存3个字段 | 无法在UI中展示完整元数据 |
| GAP-1.3 | 🟡 P3 | #1元数据 | 同一文件被ffprobe两次 | 资源浪费 |
| GAP-2.2 | 🟡 P2 | #2去重 | dedupCheck开关默认值不明确 | 用户可能不知道需要手动开启 |
| GAP-3.2 | 🟡 P2 | #3文案链 | 未建立audio→text双向关系 | 从音频无法追踪到对应文案 |
| GAP-5.2 | 🟡 P2 | #5排序 | 前端缺少排序选项UI | 用户无法可视化选择排序方式 |
| GAP-6.2 | 🟡 P2 | #6 AI排序 | System prompt过于简单 | 排序质量可能不稳定 |
| GAP-6.3 | 🟡 P2 | #6 AI排序 | LLM sort prompt硬编码 | 用户无法自定义排序逻辑 |
| GAP-7.1 | 🟡 P2 | #7关系 | 合并输出的关系写入待验证 | 全生命周期关系链可能不完整 |
| GAP-7.2 | 🟡 P2 | #7关系 | 无文件删除时的级联清理 | orphaned relations累积 |

---

## 9. 依赖链整体健康度

| 依赖链 | 实现完整度 | 关键问题 |
|--------|----------|---------|
| #1 元数据采集 | ⚠️ 70% | 数据已采集但API截断不返回 |
| #2 去重 | ⚠️ 60% | 导入时未自动执行（P0） |
| #3 文案←音频 | ✅ 90% | 三向绑定缺audio→text |
| #4 MD5缓存复用 | ✅ 95% | 参数隔离、文件校验正确 |
| #5 自动排序 | 🔴 30% | 多选项缺失+UI缺失 |
| #6 AI排序 | ⚠️ 50% | 缺少元数据输入+prompt简陋 |
| #7 全局关系 | ⚠️ 80% | 合并输出关系待验证+无清理 |

**总体健康度：68%** — 核心数据链路（MD5计算/哈希存储/缓存复用）实现扎实，但用户可见的功能层（导入触发/元数据传递/排序选项）存在严重的GAP。

---

## 10. 补充发现

### 10.1 数据类型标注偏差

`hash_store.py` 的 `_guess_type()` 函数将 `.md` 文件标注为 `text`，将 `.m4a/.mp3` 标注为 `audio`。但 `metadata` 表和 `text_content` 表中的 `content_type` 使用 `transcript/subtitle/summary/optimized` 等细粒度类型。两个分类体系不统一。

### 10.2 旧版兼容字段冗余

`files` 表包含 `related_audio/related_text/related_source` 三个单值列（旧版），同时 `file_relations` 表（新版）提供多对多关系。两个系统并存，增加了数据一致性的维护成本。

---

*Phase 1 完成。请确认 GAP 分析准确性后进入 Phase 2。*