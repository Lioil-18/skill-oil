# 第三阶段 Step 2 完成：端口统一（X-2 修复）

## 修复时间
2026-05-19 23:45 GMT+8

## 问题描述
config.yaml (8787) vs api_server.py (5000) vs main.js (5000) — 三处端口不一致。

## 修改清单

### 1. config.yaml — 端口对齐
`api.port: 8787` → `api.port: 5000`

### 2. config.yaml.example — 模板同步
`port: 8787` → `port: 5000`

### 3. api_server.py — 端口集中管理
- `create_app()` 新增：从 config.yaml 读取端口存入 `app.config['PORT']`，作为环境检测端点数据源
- `/api/environment` 端口检测：从 `app.config['PORT']` 读取而非硬编码 `5000`，显示文本跟随实际端口动态生成
- `main()` 新增 `app.config['PORT'] = args.port`，CLI 参数覆盖 config.yaml 值

### 4. main.js (Electron) — 端口配置读取
- 新增 `getApiPort()` 函数：从 config.yaml 读取端口（解析 `api.port` 或全局 `port`），缺省回退 5000，用正则解析无需额外依赖
- `startApiServer()` 使用 `getApiPort()` 动态传递 `--port`
- `API_BASE` 改为 `const API_BASE = 'http://127.0.0.1:' + getApiPort()`，不再硬编码

## 端口优先级
`CLI --port 参数 > config.yaml api.port > 默认 5000`

## 改动文件
| 文件 | 改动 |
|------|------|
| `config.yaml` | 1 行 |
| `config.yaml.example` | 1 行 |
| `src/api_server.py` | 13 行 |
| `ui/electron/main.js` | 19 行 |

## 验证
- 默认运行（无 CLI 参数）：config.yaml → 5000 ✅
- Electron 启动：main.js 读 config.yaml → spawn 带 --port ✅
- 环境检测面板：动态显示当前生效端口 ✅
- 后续切换端口：仅改 config.yaml 一处即可生效 ✅

## 引入新风险
- `getApiPort()` 用正则解析 YAML，对格式变化敏感（如 YAML 注释中含 `port:`）
  缓解：正则有行锚定 `^api:` 优先匹配 api 块内的 port

---

*记录时间：2026-05-19 23:45*