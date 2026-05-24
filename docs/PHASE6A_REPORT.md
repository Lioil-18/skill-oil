# Phase 6-A: MD5 去重引擎 — 完成报告

**时间**: 2026-05-20 02:50 GMT+8  
**原则**: wrapper/decorator/pre-post hook，不修改核心业务逻辑内部函数  
**验证**: 9/9 测试通过，3/3 编译通过

---

## 新增文件

### `src/lib/dedup.py` (90 行)
提供三个公共 API：

| 函数 | 用途 |
|------|------|
| `pre_check(filepath, task_type, params)` | 查缓存，命中返回 `{source_md5, output_path, ...}`，否则 None |
| `post_store(source_path, task_type, output_path, params)` | 写入缓存 |
| `flush_stale()` | 清理输出文件已被删除的过期条目 |

**缓存键**: `(source_md5, task_type, params_hash)` — 相同文件+相同参数才能命中

---

## 修改文件

### `src/lib/db.py`
- 新增 `dedup_cache` 表（`source_md5 + task_type + params_hash` 联合主键 + 索引）

### `src/api_server.py`
- **`/api/extract-audio`**: 在处理循环前加 `pre_check('audio_extract', {...})`，命中则跳过 ffmpeg；成功后 `post_store()`
- **`/api/transcribe-text`**: 同样模式，`pre_check('transcribe', {...})` 命中跳过 whisper；成功后 `post_store()`
- 两个端点均使用 try/except 包裹 dedup 导入和调用，确保 dedup 模块缺失时零影响降级

---

## 测试覆盖

```
Test 0: dedup_cache 表存在              ✅
Test 1: 不存在文件 → None               ✅
Test 2: 存在但未缓存 → None             ✅
Test 3: post_store + pre_check 往返     ✅
Test 4: 不同参数 → 缓存未命中           ✅
Test 5: 相同参数 → 缓存命中             ✅
Test 6: flush_stale 清理过时条目        ✅
Test 7: 过期条目 pre_check → None       ✅
Test 8: task_type 隔离验证              ✅
```

---

## 未触及的部分
- 核心业务逻辑（ffmpeg调用、whisper转写、pyannote）完全未修改
- 子标题提取 `/api/extract-subtitles` 可后续按需加入（较少使用）
- 前端无需改动（面向用户无感，透明加速）