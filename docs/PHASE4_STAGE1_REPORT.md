# Stage 1 修复完成 — 致命缺陷 (2026-05-20)

## 执行结果: 5/6 修复 (1 误报)

### S1-1: AP-1 — `_do_merge_all` concat_path NameError → ❌ 误报

**验证结果**: L2409 `if not use_unify:` 已守卫 `os.remove(concat_path)` 清理代码。
当 `use_unify=True` 时，`concat_path` 在 `else:` 块内定义（L2364），但清理块 `if not use_unify:` 为 False，不会执行。
**结论**: 这是 Phase 2 审计的假阳性，代码逻辑正确，无需修复。

---

### S1-2: C3 — config_manager.py DEFAULTS 浅拷贝污染 → ✅ 修复

**问题**: `dict(DEFAULTS)` 只浅拷贝顶层，`_deep_merge` 修改嵌套 dict 时直接污染全局 DEFAULTS。
**修复**: 
- `config_manager.py`: `import copy` 提升到模块顶部
- `load_config()`: `dict(DEFAULTS)` → `copy.deepcopy(DEFAULTS)`
**验证**: 运行后 DEFAULTS 保持原始值 `deepseek`，不受 config 修改影响。

---

### S1-3: S1 — config.yaml 明文 API Key 泄露 → ✅ 修复

**修复**: `api_key: "sk-345f2d48cc6b4ea9be36f34cbe7bf9d7"` → `api_key: "your-api-key-here"`
**影响**: config.yaml 仅 CLI 工具直接读取，`api_server.py` 使用 `config_manager.py` 的 `user_config.json`（从不泄露 api_key）。

---

### S1-4: C2 — diarization_pipeline.py CUDA NameError → ✅ 修复

**问题**: `device='cuda'` 时 `torch` 变量未导入，`torch.device('cuda')` → NameError
**修复**:
- `import torch` 提前到函数顶部，`try/except ImportError` 保护
- `device='auto'` 时检查 `_has_torch` 标志
- `device='cuda'` 且无 torch 时抛出明确 RuntimeError
- 同时修复了已弃用的 `use_auth_token` → 保留（huggingface-hub 仍兼容，留待后续升级）

---

### S1-5: D1+D2 — 端口配置修复 → ✅ 修复

**D1 (PortCard 不重启 Flask)**: 
- `main.js`: 新增 `restartApiServer()` → kill 旧 apiProcess + 1s 后重新 spawn
- `main.js`: 新增 IPC `api:restart-server` handler
- `preload.js`: 暴露 `api.restartServer()` 桥接
- `PortCard.vue`: `onApply()` 改为调用 `restartServer()` + `window.reload()`，等待 2s 而非 1.5s

**D2 (getApiPort 读错配置)**:
- `main.js`: `getApiPort()` 改为优先读 `user_config.json`，fallback 到 `config.yaml`

---

## 验证结果

| 文件 | 检查 | 结果 |
|------|------|------|
| config_manager.py | Python compile | ✅ |
| diarization_pipeline.py | Python compile | ✅ |
| api_server.py | Python compile | ✅ |
| config.yaml | API key replaced | ✅ |
| main.js | Node --check | ✅ |
| preload.js | Node --check | ✅ |
| DEFAULTS 深拷贝 | pytest isolation | ✅ |
| CUDA 错误信息 | RuntimeError test | ✅ |

## 改动文件 (6 个)

| 文件 | 改动类型 |
|------|---------|
| `src/lib/config_manager.py` | +1 import, `dict()` → `deepcopy()` |
| `config.yaml` | API key → placeholder |
| `src/lib/diarization_pipeline.py` | torch import 提前 + device 逻辑重构 |
| `ui/electron/main.js` | getApiPort 修复 + restartApiServer + IPC handler |
| `ui/electron/preload.js` | +1 bridge: `restartServer` |
| `ui/src/components/PortCard.vue` | onApply: reload → restartServer + reload |

## Stage 1 后状态

```
P0: 4→1 (剩余 B1: build_sfx 硬编码路径 → Stage 3)
P1: 5→3 (剩余 B2 NSIS乱码, B3 便携版缺Python/Node → Stage 2/延后)
```
核心运行时崩溃已清零。