# Phase 2 设计方案：依赖自愈 & 设置系统重构

**版本**: 1.0 | **日期**: 2026-05-20 | **状态**: 草案

---

## 总体架构决策

### 核心原则
1. **无环境即可用**：干净 Windows 双击 EXE → 5 分钟内全自动就绪
2. **用户数据隔离**：配置/模型/缓存全部写入 `%APPDATA%\VideoBatchToolkit\`
3. **自愈能力**：每个依赖检测失败 → 一键修复 → 热重载
4. **统一配置**：单源 `user_config.json` 替代 config.yaml + localStorage + whisper_config.json 三源分裂

### 数据流重构

```
旧架构（三源分裂）:
  config.yaml ──→ llm_client.py (CLI only)
  localStorage ─→ 前端 Pinia → request body → api_server
  whisper_config.json ─→ whisper_manager.py

新架构（统一）:
  %APPDATA%\VideoBatchToolkit\
    ├── vbt.db          (SQLite: jobs, dedup, hashes, meta)
    ├── user_config.json (统一配置: llm, whisper, hf_token, port, paths)
    ├── models\         (内置 Whisper base 模型)
    └── logs\
  
  前端 Pinia ←─→ /api/config (REST: get/set)
  whisper_manager ←─→ /api/config
  llm_client ←─→ /api/config (或命令行参数)
```

---

## 问题解决方案

### S-1: config.yaml 明文 API Key → 迁移到 user_config.json

**方案**: 创建统一配置模块 `src/lib/config_manager.py`

```
端点:
  GET  /api/config            → 返回全部配置（敏感字段脱敏）
  POST /api/config            → 批量更新
  POST /api/config/test-llm   → 测试 LLM 连接
  POST /api/config/test-hf    → 测试 HuggingFace Token

存储:
  %APPDATA%\VideoBatchToolkit\user_config.json (JSON, 可读可编辑)
  敏感字段存储为明文（不做加密，用户自行负责）
  旧 config.yaml 自动迁移一次

迁移逻辑:
  if config.yaml exists and user_config.json not exists:
    copy + redact (清空 api_key, hf_token)
    print warning: "已迁移配置，API Key 需重新输入"
```

**影响文件**: 新增 config_manager.py, config_manager.py 路由; 修改 app.js store

### S-2: 无 Python/Node 环境 → PyInstaller 单文件 + Electron 内置

**方案**:

```
打包链:
  Python 后端:  PyInstaller → api_server.exe (单文件, 内含 Python + 所有依赖)
  Whisper 模型:  base.pt (~74MB) 打包入 resources/models/
  FFmpeg:        tools/ffmpeg/bin/ (已有)
  Electron:      electron-builder → VBT-Setup.exe（内置 Node/Chromium）

NSIS 安装器增强:
  - 内置 VC++ Redist 安装
  - 安装后自动注册文件关联
  - 桌面快捷方式 + 开始菜单

SFX 备选（便携版）:
  - 7z SFX 自解压 → 双击即用（仍需 VC++ 但其他全部就绪）
```

**影响文件**: 新增 scripts/build_pyinstaller.py; 修改 build_portable.ps1, installer.nsi

### F-1: HF Token → UI 输入框

**方案**: 在 SettingsModal 内新增 `HfTokenCard.vue` 子组件

```
HfTokenCard.vue:
  ┌──────────────────────────────────┐
  │ 🤗 HuggingFace Token          [验证] │
  │ ┌────────────────────────────────┐│
  │ │ hf_xxxxxxxxxxxxxxxxxxxx        ││
  │ └────────────────────────────────┘│
  │ 状态: ✅ 已验证 或 ❌ 无效       │
  │ [保存]  [获取 Token →] [取消]  │
  └──────────────────────────────────┘

后端:
  POST /api/config/test-hf { token: "hf_..." } → HfApi().whoami()
```

**影响文件**: 新增 HfTokenCard.vue; 修改 SettingsModal.vue, api_server.py

### F-2: pyannote → 一键安装 + 状态管理

**方案**: 新增端点 + UI 卡片

```
端点:
  GET  /api/pyannote/status  → { installed, version, models_authorized }
  POST /api/pyannote/install  → pip install pyannote.audio (带进度 SSE)
  POST /api/pyannote/uninstall → pip uninstall

UI:
  PyannoteCard.vue:
  ┌──────────────────────────────┐
  │ 🎙️ pyannote.audio      [安装] │
  │ 状态: ❌ 未安装              │
  │ 安装后需: 接受两个模型协议   │
  └──────────────────────────────┘
```

**影响文件**: 新增 PyannoteCard.vue; 修改 api_server.py, SettingsModal.vue

### F-3: API 端口 → 自动回退 + 手动修改 UI

**方案**:

```
自动回退逻辑（api_server.py 启动时）:
  for port in (5000, 5001, ..., 5010):
    if socket.bind('127.0.0.1', port) succeeds:
      use this port
      break

UI:
  PortCard.vue:
  ┌──────────────────────────────┐
  │ 🌐 API 端口            [修改] │
  │ 当前: 5000 ✅ 可用           │
  │ 手动指定: [____] [应用并重启]│
  └──────────────────────────────┘

热重启:
  POST /api/config/restart-backend → 用新端口重启 Flask
  （Electron main.js 监听端口变更，重新 spawn）
```

**影响文件**: 修改 api_server.py, main.js, SettingsModal.vue

### F-4: 无内置 Whisper → 内置 base 模型

**方案**:

```
打包:
  resources/models/faster-whisper-base/  (约 74MB)
  → PyInstaller 打包进 api_server.exe 的 _MEIPASS
  → whisper_manager 优先检查内置路径

WhisperManager 修改:
  def _model_downloaded(model_name):
    # 1. 检查内置路径 (sys._MEIPASS/resources/models/)
    # 2. 检查 HF cache (现有逻辑)
    
  如果 base 在内置但 turbo 是默认:
    base 已下载 → 对用户显示"已内置"
    首次转写用 base（快速可用），后台推荐下载 turbo
```

**UI 增强**:
  WhisperDrawer 模型列表增加"内置"标签
  首次启动提示："已检测到内置 base 模型，可直接使用"

**影响文件**: whisper_manager.py, WhisperDrawer.vue, build 脚本

### F-5: 首次引导 → WelcomeWizard

**方案**:

```
WelcomeWizard.vue (在 createWindow 时检测):

页面 1: 欢迎页
  "Video Batch Toolkit 将检查您的系统环境，整个过程约需 2-5 分钟"

页面 2: 核心组件检测（自动扫描）
  ✅ FFmpeg/ffprobe       → 内置版本就绪
  ✅ Whisper 模型          → 内置 base 模型可用
  ⚠️ 推荐下载 turbo 模型 → [跳过] [后台下载]
  ❌ VC++ Redist          → [一键安装]
  ✅ Python 环境           → 已内置

页面 3: 可选配置（可跳过）
  🤖 LLM API Key:  [________] [测试连接]
  🤗 HuggingFace Token: [________] [验证]
  
页面 4: 完成
  "一切就绪！开始使用 Video Batch Toolkit"
  [进入主界面]

触发条件:
  - vbt.db 不存在（首次启动）
  - 或 user_config.json 中 first_run_completed != true
  - 用户可随时从设置中重新打开
```

**影响文件**: 新增 WelcomeWizard.vue; 修改 main.js, App.vue

### F-6: Python 后端打包 → PyInstaller

**方案**:

```
scripts/build_pyinstaller.py:
  PyInstaller 配置:
    - 入口: src/api_server.py
    - 输出: release/api_server.exe
    - 隐藏导入: faster_whisper, torch, whisper, openai, yaml, flask...
    - 数据文件: resources/models/*, config.yaml.example
    - 单文件模式

  FFmpeg: 保留外部 tools/ffmpeg/bin/（不打包进 EXE，太大）

  VC++ Redist: 打包进 NSIS 安装器（静默安装）
```

**影响文件**: 新增 build_pyinstaller.py; 修改 build_portable.ps1, installer.nsi

### F-7: LLM 配置分裂 → 统一为 user_config.json

**方案**:

```
app.js store 修改:
  - 移除 localStorage STORAGE_KEY 读写
  - 改为: GET /api/config 加载 → 展示 → POST /api/config 保存
  - api_server 不再从请求 body 接收 LLM 配置
  - 后端从 config_manager 读取 api_key/api_base/model

llm_client.py 修改:
  - 优先读 user_config.json，fallback config.yaml（兼容旧版）
  - 添加 --user-config 参数
```

**影响文件**: app.js store, api_server.py LLM 端点, llm_client.py, config_manager.py

### F-8: whisper_config.json 位置 → 迁移至用户目录

**方案**:

```
whisper_manager.py 修改:
  CONFIG_FILE = get_user_config_dir() / 'whisper_config.json'
  (使用与 db.py 相同的 get_user_data_dir() 路径逻辑)

迁移: 如果旧位置存在且新位置不存在，自动复制
```

**影响文件**: whisper_manager.py

### U-1~U-8: 交互打磨

| # | 方案 |
|---|------|
| U-1 | WhisperDrawer.onDelete 前加 `dialog.warning({ title: '确认删除', content: ... })` |
| U-2 | FfmpegDrawer.onSelectPath 保存路径到 user_config.json，后端优先读取 |
| U-3 | WhisperDrawer modelPath 改为从后端获取真实路径（`/api/whisper/cache-path`） |
| U-4 | env/check 合并 ffprobe 到 ffmpeg 项内，不再单独列出 |
| U-5 | 删除 config.yaml 中的 paths.ffmpeg/ffprobe 字段（或用后端读取实现 U-2） |
| U-6 | SettingsModal 首次打开不自动测试 LLM；改为显示 saved 状态 + [测试]按钮 |
| U-7 | env/check 中添加红色阈值（<1GB 红色, 1-5GB 黄色, >5GB 绿色） |
| U-8 | pip 检查失败时提供修复按钮：`action: 'fix-pip'` → `pip install -r requirements.txt` |

---

## 实现顺序（依赖链）

```
阶段 2A: 基础设施（无依赖，可并行）
  ├── config_manager.py (统一配置模块)
  ├── whisper_config.json 迁移
  └── HF Token + pyannote 端点

阶段 2B: 设置 UI 重构（依赖 2A）
  ├── HfTokenCard.vue
  ├── PyannoteCard.vue
  ├── PortCard.vue
  ├── SettingsModal.vue 重构（U-4/6/7/8 打磨）
  └── app.js store 迁移到统一配置

阶段 2C: Whisper 内置 + 引导（依赖 2A）
  ├── whisper_manager 内置模型检测
  ├── WelcomeWizard.vue
  └── U-1/3 打磨

阶段 2D: 打包链（依赖 2A/2B/2C）
  ├── PyInstaller 配置
  ├── electron-builder / NSIS 增强
  └── VC++ Redist 集成

阶段 2E: 端到端测试
  ├── 干净 VM 安装测试
  ├── 首次启动引导测试
  └── 依赖自愈全流程测试
```

---

## 文件变更清单

| 操作 | 文件 | 说明 |
|------|------|------|
| **新增** | `src/lib/config_manager.py` | 统一配置读写模块 |
| **新增** | `ui/src/components/HfTokenCard.vue` | HF Token 输入+验证 |
| **新增** | `ui/src/components/PyannoteCard.vue` | pyannote 安装+状态 |
| **新增** | `ui/src/components/PortCard.vue` | 端口修改+重启 |
| **新增** | `ui/src/components/WelcomeWizard.vue` | 首次启动引导 |
| **新增** | `scripts/build_pyinstaller.py` | PyInstaller 打包脚本 |
| **修改** | `src/api_server.py` | +8 端点 (config, pyannote, port restart, cache-path) |
| **修改** | `src/lib/whisper_manager.py` | 内置模型路径 + 配置迁移 |
| **修改** | `src/lib/db.py` | config_manager 集成 |
| **修改** | `ui/src/components/SettingsModal.vue` | 新增 3 卡片 + 打磨 |
| **修改** | `ui/src/components/WhisperDrawer.vue` | U-1/3 修复 |
| **修改** | `ui/src/components/FfmpegDrawer.vue` | U-2 实现 |
| **修改** | `ui/src/components/LlmDrawer.vue` | 统一配置对接 |
| **修改** | `ui/src/stores/app.js` | 移除 localStorage，对接 config API |
| **修改** | `ui/electron/main.js` | 端口热重启 + 引导检测 |
| **修改** | `ui/src/App.vue` | WelcomeWizard 入口 |
| **修改** | `ui/src/components/MergeView.vue` | 引导触发逻辑 |
| **修改** | `config.yaml` | 清空 api_key，标注迁移说明 |
| **修改** | `scripts/build_portable.ps1` | 含 api_server.exe |
| **修改** | `scripts/installer.nsi` | VC++ 集成 |
| **弃用** | `config.yaml` 中 `paths.*` 和 `llm.api_key` | 迁移后无效 |

---

## 验收标准

1. 干净 Windows 10/11 VM → 双击安装 → 5 分钟内进入主界面且可用
2. 所有依赖检测失败 → 一键修复 → 不重启即可用（端口除外）
3. API 端口冲突 → 自动下一端口 → 前端自动跟随
4. 配置文件 100% 在用户目录，项目目录可任意移动/删除
5. 内置 base 模型首次转写立即可用
6. 无明文 API Key 在项目目录