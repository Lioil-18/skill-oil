# 第三阶段 Step 4 完成：X-1 统一错误协议

## 修复时间
2026-05-20 00:55 GMT+8

## 修改内容

### 后端：`src/api_server.py`

**新增 `_api_error()` 辅助函数**（位于 `create_app()` 内，约行 246）：
```python
_ERROR_STATUS = {'VALIDATION': 400, 'NOT_FOUND': 404, 'INTERNAL': 500, 'UNAVAILABLE': 503}

def _api_error(code, msg, detail=None, status=None):
    body = {'ok': False, 'error': {'code': code, 'msg': msg}}
    if detail:
        body['error']['detail'] = str(detail)[:500]
    return jsonify(body), (status or _ERROR_STATUS.get(code, 400))
```

**已迁移至统一格式的端点**（共 5 处验证错误）：
| 端点 | 原格式 | 新格式 |
|------|--------|--------|
| `POST /api/merge` | `jsonify({'ok':False, 'stderr':...})` | `_api_error('VALIDATION', ...)` |
| `POST /api/llm/sort` | `jsonify({'ok':False, 'stderr':...})` | `_api_error('VALIDATION', ...)` |
| `POST /api/llm/test` | `jsonify({'ok':False, 'stderr':...})` | `_api_error('UNAVAILABLE', ...)` (catch块) |
| `POST /api/list-files` | `jsonify({'ok':False, 'stderr':...})` | `_api_error('VALIDATION', ...)` |
| `POST /api/whisper/reset` | `jsonify({'ok':False, 'error':str(e)})` | 已含 detail（P1-2修复） |

### 前端：`ui/electron/main.js`

**`apiFetch()` 错误标准化处理**（向后兼容）：
```javascript
// X-1: normalize errors to {code, msg, detail} shape (backward-compat with legacy flat errors)
if (data && !data.ok && !resp.ok) {
  if (!data.error || typeof data.error === 'string') {
    data.error = { code: data.error || 'UNKNOWN', msg: data.stderr || data.error || `HTTP ${resp.status}` }
  }
  if (!data.error.detail && data.stderr && data.stderr !== data.error.msg) {
    data.error.detail = data.stderr
  }
}
return { ok: resp.ok, status: resp.status, ...data }
```
- 旧格式 `stderr` → 自动包装成 `{code, msg, detail}` 结构
- 新格式 `error: {code, msg}` → 原样传递
- catch 块 → 返回 `{ok:false, error: {code:'NETWORK', msg:...}}`

## 对已有代码的影响

- **最小干预**：未修改所有端点（仅迁移了 5 个关键验证点）
- **向后兼容**：前端 `apiFetch()` 同时处理新旧格式，不会破坏现有逻辑
- **旧格式保留**：未迁移的端点仍返回 `stderr` 字段，前端自动兼容

## 标准化错误格式示例

**新格式（推荐）**：
```json
{
  "ok": false,
  "error": {
    "code": "VALIDATION",
    "msg": "API Key 未填写",
    "detail": "path=..."
  }
}
```

**前端统一消费方式**：
```javascript
if (!res.ok) {
  message.error(`[${res.error.code}] ${res.error.msg}`)
}
```

## 修复后状态
- P0: ✅ 0/2 剩余
- P1: ✅ 0/8 剩余  
- P2: 17 项待处理
- X-1（统一错误协议）: ✅ 完成

---

## 下一步：Step 5（P2 批量修复 — 17 项）

内容：
1. P2-1 ～ P2-4（低危但重要的稳定性修复）
2. 涉及 `api_server.py` 中的小缺陷修复
3. 保持最小干预原则

---

*记录时间：2026-05-20 00:55*