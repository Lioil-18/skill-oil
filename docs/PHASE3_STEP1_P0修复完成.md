# 第三阶段 Step 1 完成：P0 级崩溃 Bug 修复

## 修复时间
2026-05-19 23:35 GMT+8

## 修复内容

### P0-1：`/api/merge` 端点 `preset` 变量未定义

**文件**：`src/api_server.py`  
**位置**：`merge()` 函数，约 L1245

**修复前**：
```python
def merge():
    data = request.json or {}
    directory = data.get('directory', '')
    encoder = data.get('encoder', 'libx264')
    crf = int(data.get('crf', 23))
    output_name = data.get('output_name', 'merged')
    # preset 未定义！
    cmd = [..., '-preset', preset, ...]  # ← NameError
```

**修复后**：
```python
def merge():
    data = request.json or {}
    directory = data.get('directory', '')
    encoder = data.get('encoder', 'libx264')
    preset = data.get('preset', 'veryfast')   # ← 新增
    crf = int(data.get('crf', 23))
    output_name = data.get('output_name', 'merged')
    cmd = [..., '-preset', preset, ...]  # ← 正常
```

**验证**：`preset` 默认值 `'veryfast'`，与前端 `MergeTab.vue` 中 `mergeConfig.preset` 的默认值一致。

---

### P0-2：`_do_merge_all` unify 模式下 `concat_path` 未定义

**文件**：`src/api_server.py`  
**位置**：`_do_merge_all()` 函数清理块，约 L1862

**修复前**：
```python
        # 清理 temp 文件
        try: os.remove(concat_path)   # ← unify 模式下 concat_path 未定义 → NameError
        except: pass
        try: os.remove(stderr_path)
        except: pass
```

**修复后**：
```python
        # 清理 temp 文件
        if not use_unify:
            try: os.remove(concat_path)   # ← 仅非 unify 模式执行
            except: pass
        try: os.remove(stderr_path)
        except: pass
```

**逻辑说明**：
- `use_unify=True` 时使用 filter_complex 方案，不生成 `concat_*.txt` 临时文件
- `use_unify=False` 时生成 `concat_path`，需要清理
- 修复后两种路径均不再触发 `NameError`

---

## 验证方式

```bash
# 1. 启动 Flask API
cd C:\Users\36434\.qclaw\workspace\video-batch-toolkit
python src/api_server.py --port 5000

# 2. 测试 /api/merge（P0-1 验证）
curl -X POST http://127.0.0.1:5000/api/merge \
  -H "Content-Type: application/json" \
  -d '{"directory":"C:/temp/test_videos","output_name":"test"}'
# 预期：不再返回 500，而是正常执行或返回合理错误（如目录不存在）

# 3. 测试 /api/merge-all unify 模式（P0-2 验证）
curl -X POST http://127.0.0.1:5000/api/merge-all \
  -H "Content-Type: application/json" \
  -d '{"directories":["C:/temp/test_videos"],"target_width":1920,"target_height":1080}'
# 预期：unify 模式正常完成清理，不崩溃
```

---

## 当前状态

| 项目 | 状态 |
|------|------|
| P0-1（`preset` 未定义） | ✅ 已修复 |
| P0-2（`concat_path` 未定义） | ✅ 已修复 |
| 文件改动 | `src/api_server.py` 两处 |
| 引入新风险 | 无 |

---

## 下一步

等待用户确认后进入 **Step 2**：修复 X-2（config.yaml 端口统一）。

**Step 2 内容预告**：
- `config.yaml` 中端口为 `8787`
- `api_server.py` 默认端口为 `5000`
- `main.js` 中硬编码 `5000`
- 需要统一为一处配置源

---

*记录时间：2026-05-19 23:35*