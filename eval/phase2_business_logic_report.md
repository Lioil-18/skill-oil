# Phase 2: 业务逻辑与依赖链完整性评估报告

**阶段:** P2  
**日期:** 2026-05-24  
**前置依赖:** Phase 1 (GAP已确认)  

---

## 1. 评估方法

逐条追踪 7 条核心依赖链，从入口到出口的每一个分支路径进行代码级验证：

| 方法 | 说明 |
|------|------|
| 路径追踪 | 对每个端点，追踪从请求到数据库写入的完整调用链 |
| 边界条件 | 文件不存在/无音频流/ffprobe 失败/LLM 超时/缓存命中 等场景 |
| 数据一致性 | files ↔ metadata ↔ file_relations ↔ dedup_cache ↔ text_content 五表交叉校验 |
| 依赖链断点 | 在流水线不同阶段模拟故障，验证降级策略 |

---

## 2. 依赖链 #1：导入元数据采集链

### 2.1 正常路径 ✅

```
dialog:select-video-files
  → Vue watcher detects sortOrder change
    → fetchMissingMeta() → api.metaBind({files})
      → IPC → POST /api/meta/bind
        → bind_batch() → bind_meta() per file
          → get_hashes() — check if already hashed
          → compute_and_store() — if not, MD5+SHA256+size → files 表
          → _extract_meta() — ffprobe → 11 fields
          → INSERT INTO metadata (extra as JSON) — ON CONFLICT DO UPDATE
        → 返回 {md5, entry_id}  (⚠️ Phase 1 GAP-1.1: 不返回完整元数据)
```

### 2.2 文件不存在 ✅

```python
# meta_bindings.py:bind_meta() L~
if not os.path.isfile(filepath):
    return None  # → bind_batch 返回 {fp: None} → 前端收到 bound[fp]=None
```

**结论：** 正确处理。前端 `fetchMissingMeta()` 会标记 `specMetaCache.set(p, {error: true})`。

### 2.3 ffprobe 失败 ✅

```python
# meta_bindings.py:_extract_meta() — except 分支
try:
    raw = run_ffprobe(filepath)
    params = extract_params(raw)
except Exception as e:
    return {
        'file_size': st.st_size,          # ← 文件大小仍可获取
        'codec_name': None, 'width': None, # ← 视频元信息清空
        '_extract_error': str(e),          # ← 错误原因保留
    }
```

**结论：** ffprobe 失败不中断流程，文件大小、MD5、SHA256 仍被正确存储。

### 2.4 同一文件重复导入 ✅

```python
# db.py — INSERT OR REPLACE (ON CONFLICT)
# files 表: UNIQUE(filepath) → 覆盖旧记录
# metadata 表: ON CONFLICT(md5, filepath) DO UPDATE → 不覆盖 audio_path/text_path
```

**结论：** 重复导入不会丢失已有绑定（audio_path/text_path 保留），仅更新 file_size 和元数据。

### 2.5 超大文件哈希计算 ✅

```python
# hash_store.py:compute_hashes() — 64KB 块读取
for chunk in iter(lambda: f.read(65536), b''):
    h.update(chunk)
```

**结论：** 不会因文件大小导致内存溢出。

### 2.6 批量导入中的个别失败 ✅

```python
# hash_store.py:compute_and_store_batch()
for fp in filepaths:
    try:
        # ... compute + store ...
    except Exception as e:
        result[fp] = {'error': str(e)}  # 单个文件失败，不中断批量
```

**结论：** 批量操作中单个文件失败不影响其他文件。

---

## 3. 依赖链 #2 / #4：MD5 去重链

### 3.1 dedup pre_check 正常路径 ✅

```python
# dedup.py:pre_check()
md5 = _get_input_md5(filepath)        # → files 表查 MD5
ph = _params_hash(params)             # → md5(json.dumps(params, sort_keys=True))[:16]
row = fetch_one('... dedup_cache WHERE source_md5=? AND task_type=? AND params_hash=?')
if row and row['output_path'] and os.path.exists(row['output_path']):
    return cached_result
# 缓存文件不存在 → 自动清理
elif row and not os.path.exists(row['output_path']):
    execute('DELETE FROM dedup_cache ...')  # ✅ 自动清理脏数据
```

### 3.2 dedup post_store ✅

```python
# dedup.py:post_store()
out_md5 = _get_input_md5(output_path)  # ← 计算输出文件的 MD5，存入 dedup_cache.output_md5
```

**结论：** dedup_cache 同时存储源文件和输出文件的 MD5，支持双向追溯。

### 3.3 params_hash 确定性 ✅

```python
hashlib.md5(json.dumps(params or {}, sort_keys=True).encode()).hexdigest()[:16]
```

`sort_keys=True` 保证 `{'a':1,'b':2}` 和 `{'b':2,'a':1}` 产生相同 hash。

### 3.4 参数变化时的正确隔离 ✅

| 调用 | params | params_hash |
|------|--------|------------|
| extract-audio | {format:'m4a', sample_rate:48000, channels:2, bitrate:'192k'} | hash_A |
| extract-audio | {format:'mp3', sample_rate:48000, channels:2, bitrate:'192k'} | hash_B ≠ hash_A |

**结论：** 不同参数产生不同缓存条目，参数隔离正确。

### 3.5 flush_stale 触发时机 ⚠️

`flush_stale()` 只在 `api_server.py` 启动时调用一次：

```python
# api_server.py main ≈ L3300
try:
    removed = flush_stale()
    print(f'[API] Dedup cleanup: removed {removed} stale entries')
except Exception as e:
    print(f'[API] Dedup cleanup skipped: {e}')
```

**🟡 P2 发现 F-2.1: flush_stale 仅在启动时执行**

长时间运行（数小时连续处理）期间，用户手动删除输出文件后去重缓存不会自动清理。建议增加定时清理（如在每次 pre_check 时附带清理）或每隔 N 次操作执行一次。

### 3.6 detect-duplicates 逻辑追踪 ✅

`/api/detect-duplicates` 的三级判断：
1. Layer 1 — MD5 完全匹配 → 自动 duplicate
2. Layer 2 — JSON fallback：名称 + 大小 + 时长 + 创建时间 + 编码器，≥2 匹配 → 疑似 duplicate
3. 返回 `duplicate_groups`，前端决定保留哪个

**但如 Phase 1 GAP-2.1 所指出，此端点仅在合并时手动触发。**

---

## 4. 依赖链 #3：文案提取依赖音频提取链

### 4.1 正常路径 ✅

```
/api/transcribe-text
  → _ensure_transcription(vp)
    → 查找已有音频（按文件名: {basename}.m4a / {basename}.mp3）
      → 找到 → 跳过音频提取 ✅
      → 找不到 → _extract_audio_for_transcription() ✅
    → whisper_manager.transcribe(ap)
      → segments 列表
    → _build_markdown(segments)
      → .md 文件写入 OUTPUT_DIR
    → save_text_content(tp, text_content, 'transcript', vp)  ✅
    → associate_multi(vp, tp, 'text')   ✅ 视频→文案关系
    → associate_multi(vp, ap, 'audio')  ✅ 视频→音频关系
```

### 4.2 音频查找逻辑 — MD5 精确性 ⚠️

当前使用**文件名匹配**查找已有音频：
```python
base = os.path.splitext(os.path.basename(vp))[0]
for ext in ('.m4a', '.mp3'):
    ap = os.path.join(output_dir, f'{base}{ext}')
    if os.path.isfile(ap): break
```

**🟡 P2 发现 F-4.1: 音频文件查找依赖文件名而非 MD5**

如果用户重命名了音频文件，系统找不到已有音频，会重新提取。应增加 `file_relations` 表的 MD5 查询作为优先级更高的查找路径：
```python
# 理想路径
rel = get_related_multi(vp, 'audio')
if rel and rel[0].get('filepath') and os.path.isfile(rel[0]['filepath']):
    ap = rel[0]['filepath']  # ← MD5精确匹配
```

### 4.3 视频无音频流 ✅

`/api/extract-audio` 中：
```python
chk = _run_cmd(['ffprobe', ..., vp], timeout=10)
if not chk['ok'] or 'audio' not in (chk['stdout'] or ''):
    results.append({..., 'error': '无有效音频流'})
```

**结论：** 无音频流时正确返回错误，不会创建空音频文件。

### 4.4 三向绑定的缺失边 🟡

**Phase 1 GAP-3.2 确认：** 当前绑定了 video→audio 和 video→text，但**未绑定 audio→text**。

```python
# transcribe-text 中只写了这两条：
associate_multi(vp, ap, 'audio')  # 视频→音频
associate_multi(vp, tp, 'text')   # 视频→文本
# 缺少: associate_multi(ap, tp, 'text')  # 音频→文本
```

**影响：** 从音频文件无法直接查询对应的文案文件。如果用户想"我有这个 m4a，看看它的文案是什么样的"，需要绕道通过视频的 MD5 才能找到。

### 4.5 音频提取失败时的连锁反应 ✅

```
FFmpeg 音频提取失败
  → ap = None
  → whisper_manager.transcribe(ap) → lose
  → traceback.print_exc() — 错误被记录
  → 返回 {'ok': False, 'error': str(e)}
  → 不写入 file_relations / text_content
```

**结论：** 音频提取失败不会创建脏数据。

### 4.6 Whisper 模型未下载 ✅

```python
# whisper_manager.py — 模型加载
if not model_exists(model_name):
    # 自动下载（或提示用户先下载）
```

**结论：** 模型缺失时有明确的错误提示。

---

## 5. 依赖链 #5：自动排序规则体系

### 5.1 natural_sort_key 边界条件 ✅

```python
# smart_sorter.py
def natural_sort_key(name):
    digits = re.search(r'\d+', name)
    if not digits:
        return (1, 0, pinyin_key(name), name.lower())
        # has_digits=False → 排后面, numeric=0, pinyin, raw
    return (0, int(digits.group()), pinyin_key(name), name.lower())
```

| 文件名 | 排序键 | 排序位置 |
|--------|--------|---------|
| `video_001.mp4` | (0, 1, "video", "video_001.mp4") | 第1 |
| `video_010.mp4` | (0, 10, "video", "video_010.mp4") | 第2 |
| `video_100.mp4` | (0, 100, "video", "video_100.mp4") | 第3 |
| `abc.mp4` (纯字母) | (1, 0, "abc", "abc.mp4") | 第4（无数字排后面）|

### 5.2 pypinyin 不可用时的 fallback ✅

```python
try:
    from pypinyin import lazy_pinyin
    return ''.join(lazy_pinyin(s))
except ImportError:
    return s  # ← 直接返回原始字符串作为 fallback
```

### 5.3 排序选项缺失 🔴

**Phase 1 GAP-5.1 确认：** 当前只有 natural_sort_key 一种方法。时长/大小/时间/分辨率排序均未实现。

### 5.4 排序结果传递到合并 ✅

MergeTab.vue `startMerge()` 传递 `sortOrder` 到 `executeMerge()`，后者调用 `/api/merge-all` 时传递 `sort_order` 参数。后端 `_do_merge_all()` 按接收到的顺序处理文件。

**结论：** 前端排序结果能正确传递到合并操作。

---

## 6. 依赖链 #6：AI 排序规则体系

### 6.1 LLM 调用失败降级 ✅

```python
# api_server.py:llm_sort()
response = call_llm(client, prompt, model, ..., timeout=120)
# 解析 JSON
try:
    order = json.loads(response.strip())
except json.JSONDecodeError:
    # Fallback to original filename order
    order = [os.path.basename(f) for f in files]
```

**🟡 P2 发现 F-6.1: Fallback 未通知用户降级原因**

LLM 失败时，前端收到排序结果但不知道"这是 LLM 排序"还是"fallback 的文件名排序"。

### 6.2 无可用 LLM 配置 ✅

```python
# llm_sort 开头
client = get_client(provider, api_key, api_base)
if not client:
    # 降级到文件名排序
    order = [os.path.basename(f) for f in files]
```

**结论：** 无 LLM 配置时直接降级，不会报错。

### 6.3 视频无音频流时的 AI 排序 ⚠️

`_ensure_transcription()` 对每个视频调用：无音频流 → whisper 转录失败 → `txt` 为空字符串。LLM prompt 中该视频只有文件名无内容。

**🟡 P2 发现 F-6.2: 无音频视频在 AI 排序中丢失内容**

LLM 只能根据文件名猜测排序位置，排序质量下降。

### 6.4 AI 排序超时风险 ⚠️

LLM 排序需对 N 个视频逐个进行音频提取+转录（耗时 × N），再一次性发送 LLM。N 个视频的处理是顺序的：

```python
for vp in files:
    ap, tp, txt = _ensure_transcription(vp)  # ← 顺序执行，每个可能 1-5 分钟
```

**🟡 P2 发现 F-6.3: AI 排序前的文案提取是顺序执行**

对于 10 个视频，如果每个转录需 3 分钟，总耗时 30 分钟。前端 `api:llm-sort` 的 timeout 设为 0（无限制），但用户体验差。

### 6.5 MetaBind 缺失导致视频元数据不可用 🔴

**Phase 1 GAP-1.1 的级联效应：** 由于 `/api/meta/bind` 不返回完整元数据，LLM sort 的 `_ensure_transcription()` 也无法复用已有元数据（时长/分辨率/创建时间），只能从头转录。LLM sort prompt 质量因此受限。

---

## 7. 依赖链 #7：全局文件关系固化

### 7.1 merge_sources 表写入 ✅

**Phase 1 GAP-7.1 已确认：** 合并成功后确实写入 merge_sources 表：

```python
# api_server.py _do_merge_all() L~ 
# P0-3: save merge_sources table
with _txn():
    for sf in sorted_files:
        src_md5 = get_hashes(sf).get('md5', '')
        _db_exec(
            'INSERT OR REPLACE INTO merge_sources (...) VALUES (...)',
            (job_id, sf, src_md5, output_path, output_md5))
```

### 7.2 file_relations 合并输出缺失 ⚠️

注意到 merge_sources 写入后，**并没有调用 `associate_multi()` 建立 file_relations**。合并输出文件没有与源文件建立 relation_type='source' 的关系。

**🟡 P2 发现 F-7.1: 合并输出文件未写入 file_relations**

`merge_sources` 表有 job_id + source_md5 → output_md5 的数据，但 `file_relations` 表缺少 output → sources 的关系。通过 `get_related_multi(output_path, 'source')` 无法找到源文件。

### 7.3 文件删除无关系清理 🔴

**Phase 1 GAP-7.2 确认：** 

- `dedup_cache` 有 `flush_stale()`，启动时检查输出文件是否仍存在
- `text_content` 有 `validate_text_content()` 和 `clean_stale_text_content()` 但**未在定时任务中调用**
- `file_relations` **完全没有 stale 清理机制**
- `metadata` **完全没有 stale 清理机制**

**🟡 P2 发现 F-7.2: file_relations 和 metadata 表无 stale 清理**

用户删除视频文件后，其 file_relations 和 metadata 记录永久残留在数据库中。

### 7.4 双向查询支持 ✅→⚠️

`get_related_multi()` 支持 `source_md5 → related_md5` 单向查询。如需反向查询（`related_md5 → source_md5`），需要查 `idx_filerel_rel` 索引。代码中共有该索引的 DDL，但**无反向查询的便捷函数**。

**🟡 P2 发现 F-7.3: 缺少反向关系查询函数**

例如从文案文件反查"这个文案是从哪个视频生成的"，需要通过 `related_md5` 字段手动 SQL 查询。

---

## 8. 跨依赖链问题

### 8.1 ffprobe 重复调用 🟡

**Phase 1 GAP-1.3 追踪：**

同一流程中，同一视频可能被 ffprobe 调用多达 3 次：

| 时机 | 调用者 | 目的 |
|------|--------|------|
| 导入时 | `bind_meta()` → `_extract_meta()` | 全量元信息 |
| 合并前 | `checkVideoSpecs()` | 分辨率/帧率（仅） |
| 合并中 | `_do_merge_all()` → probe | 检查音频流 |

**🟡 P3 发现 F-8.1: 同一视频被 ffprobe 3 次，应统一缓存**

建议在 `_extract_meta()` 后缓存 `metadata.extra` 的 JSON 解析结果，后续所有查询都从 metadata 表读取，避免重复 ffprobe。

### 8.2 五表数据一致性风险 🟡

存在 5 个相关的数据表（files, metadata, file_relations, dedup_cache, text_content），但缺少统一的"全链路一致性校验"：

**🟡 P2 发现 F-8.2: 缺少跨表一致性校验工具**

建议增加 `/api/validate-consistency` 端点，检查：
- files 中有 MD5 但 metadata 中无对应记录
- file_relations 的 source_md5/related_md5 是否能解析到 files 表中的 filepath
- dedup_cache 的 source_md5 和 output_md5 是否有效

### 8.3 错误响应格式不统一 ⚠️

api_server.py 中有两种错误返回格式：

```python
# 格式A（新版）
return jsonify({'ok': False, 'error': {'code': 'VALIDATION', 'msg': '...'}})

# 格式B（旧版）
return jsonify({'ok': False, 'stderr': '...'})
```

Electron main.js 的 `apiFetch()` 尝试统一两种格式（normalize errors），但部分旧版端点（如 /api/extract-subtitles）仍输出 `stderr` 而不是 `error.code+msg`。

---

## 9. 依赖链完整性评分

| 依赖链 | 正常路径 | 异常降级 | 数据一致性 | 性能 | 总分 |
|--------|---------|---------|-----------|------|------|
| #1 元数据采集 | ✅ | ✅ | ⚠️ 截断 | ⚠️ 重复ffprobe | **75%** |
| #2/#4 去重 | ✅ | ✅ | ✅ | ⚠️ 非自动触发 | **70%** |
| #3 文案←音频 | ✅ | ✅ | ⚠️ 音频→文案缺失 | ✅ | **85%** |
| #5 自动排序 | ⚠️ 选项少 | ✅ | — | ✅ | **55%** |
| #6 AI排序 | ⚠️ 缺少元数据 | ✅ fallback | ⚠️ 无元数据输入 | ⚠️ 顺序文案提取 | **55%** |
| #7 全局关系 | ✅ | ⚠️ 无stale清理 | ⚠️ merge缺失 | ✅ | **65%** |

**总体业务逻辑完整性: 68%**

---

## 10. Phase 2 新发现汇总

| 编号 | 严重性 | 依赖链 | 发现 | 建议 |
|------|--------|--------|------|------|
| F-2.1 | 🟡 P2 | #2去重 | flush_stale 仅在启动时执行，长时间运行无定期清理 | 每次 pre_check 附带过期清理 |
| F-4.1 | 🟡 P2 | #3文案链 | 音频查找依赖文件名，非 MD5 | 优先用 file_relations 的 MD5 查询 |
| F-6.1 | 🟡 P2 | #6 AI排序 | LLM fallback 未通知用户 | 返回结果中标明 fallback 原因 |
| F-6.2 | 🟡 P2 | #6 AI排序 | 无音频视频在 AI 排序中仅靠文件名 | 补充视频元数据（时长/分辨率） |
| F-6.3 | 🟡 P2 | #6 AI排序 | 文案提取顺序执行，10视频可能30分钟 | 并行音频提取+转录 |
| F-7.1 | 🟡 P2 | #7关系 | 合并输出未写入 file_relations | 补充 associate_multi 调用 |
| F-7.2 | 🟡 P2 | #7关系 | 无 file_relations/metadata stale清理 | 增加定期一致性校验 |
| F-7.3 | 🟡 P3 | #7关系 | 缺少反向关系查询函数 | 增加 get_source_multi() |
| F-8.1 | 🟡 P3 | 跨链 | 同一视频 ffprobe 3 次 | metadata 表统一缓存 |
| F-8.2 | 🟡 P2 | 跨链 | 五表缺少一致性校验 | /api/validate-consistency |

---

## 11. Phase 2 结论

**核心数据链路扎实，异常降级策略完善。** 主要问题集中在：

1. **用户界面层的功能缺失** — 排序选项不完整、AI排序元数据缺失 → 从 P1 继承
2. **数据维护策略缺失** — 无周期性 stale 清理、缺少一致性校验 → P2 新发现
3. **MD5 查询未被充分利用** — 音频查找用文件名而非 MD5、反向关系查询缺失 → P2 新发现

**下一阶段 (Phase 3)：用户体验与交互流程评估。** 聚焦前端的文件添加→排序→去重→合并完整流程，验证依赖链在 UI 层的透明度。

---

*Phase 2 完成。请确认后进入 Phase 3。*