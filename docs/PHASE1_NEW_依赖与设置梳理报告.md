# 第一阶段报告：现有依赖逻辑与系统设置界面全面梳理

**时间**: 2026-05-20 03:06 GMT+8  
**范围**: 只读梳理，零修改

---

## 一、核心组件依赖现状

### 1. FFmpeg + ffprobe

| 维度 | 现状 | 问题 |
|------|------|------|
| **路径** | `tools/ffmpeg/bin/ffmpeg.exe`，通过 `_ffmpeg_bin()` 解析 | ✅ 已是相对路径，平台感知 |
| **加载** | main.js 注入 PATH 环境变量 → Pythonines `ffmpeg` 命令 | ❌ 依赖 main.js PATH 注入，Python 直接跑不生效 |
| **检测** | `/api/ffmpeg/detail`：先 `ffmpeg -version`（需PATH），再 fallback `_ffmpeg_bin('ffmpeg') -version` | ⚠️ fallback 可达但路径不匹配时静默失败 |
| **安装** | `/api/env/install-ffmpeg` → powershell `install_ffmpeg.ps1` | ❌ 无前端进度反馈 |
| **配置** | config.yaml 有 `paths.ffmpeg`/`paths.ffprobe` | ❌ 定义但从未被代码读取 |
| **版本管理** | 无版本对比，仅检查 major >= 4 | ⚠️ 无更新/回退机制 |

### 2. Python 后端

| 维度 | 现状 | 问题 |
|------|------|------|
| **打包** | 未打包，开发模式 `python src/api_server.py` | ❌ 分发需用户安装 Python + 依赖 |
| **启动** | main.js `findPython()` → tools/python/ → system PATH → venv | ⚠️ 无版本验证匹配 |
| **端口** | 默认5000，`--port` CLI 覆盖。`app.config['PORT']` 仅在 env/check 读取 | ❌ 端口冲突无自动切换 |
| **重启** | 无热重启机制 | ❌ 端口修改后需手动重启全应用 |
| **config.yaml** | 包含 headers `api.port: 5000` | ⚠️ main.js 有独立 `getApiPort()` 读 config，双重路径 |

### 3. VC++ Redist

| 维度 | 现状 | 问题 |
|------|------|------|
| **检测** | `/api/env/check` 读注册表 `SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\X64` | ✅ 方法正确 |
| **缺失处理** | 前端仅"下载 VC++ Redist"链接 | ❌ 无自动安装，NSIS 未集成 |
| **版本匹配** | 固定查 VS 14.0 (2015-2022) | ✅ |

### 4. Whisper 模型

| 维度 | 现状 | 问题 |
|------|------|------|
| **下载路径** | faster-whisper 默认 HuggingFace cache：`~/.cache/huggingface/hub/` | ⚠️ 前端 WhisperDrawer 写死后端路径为错误的 `~/.cache/whisper` |
| **版本管理** | `whisper_config.json` 存储 `model` + `device` | ✅ 功能完整 |
| **内置模型** | **无**。首次使用必须下载 | ❌ 新用户首次转写需联网下载 1.6GB |
| **下载** | download_model + switch_model 两个入口 | ⚠️ 无断点续传 |
| **删除** | 遍历多个缓存路径删除 | ⚠️ 不可删除当前使用模型，无批量清除 |
| **进度** | 1500ms 轮询 `/api/whisper/progress` | ⚠️ 不是实时推送 |
| **UI** | 下载/切换/删除按钮完整 | ✅ 交互状态清晰 |

### 5. LLM 配置

| 维度 | 现状 | 问题 |
|------|------|------|
| **存储** | localStorage `vbt_llm_config` + config.yaml `llm.api_key` | 🔴 **config.yaml 包含明文 DeepSeek API Key** `sk-345f2d48cc6b4ea9be36f34cbe7bf9d7` |
| **加密** | 无，明文 localStorage + 明文 yaml | 🔴 安全风险 |
| **测试** | `/api/llm/test` 发送测试请求 | ✅ 已有超时处理 (P1-4 修复) |
| **UI** | LlmDrawer.vue: provider/model/apiBase/apiKey/timeout/retries + Prompt模板 | ✅ 功能完整 |
| **保存** | 仅 localStorage，config.yaml 独立维护 | ⚠️ 配置分裂 |

### 6. HuggingFace Token

| 维度 | 现状 | 问题 |
|------|------|------|
| **存储** | config.yaml `subtitle.hf_token` | ❌ 仅 yaml，无 localStorage 同步 |
| **UI** | 无。`env/check` 有 `hf-token-guide` action 只打开网页 | 🔴 **无输入框**，用户需手动编辑 yaml |
| **验证** | `env/check` 中 HfApi().whoami() 测试 | ✅ |

### 7. pyannote.audio

| 维度 | 现状 | 问题 |
|------|------|------|
| **安装** | 无内置 | ❌ 用户需自己 pip install |
| **检测** | `env/check` 仅 `import pyannote.audio` 测试 | ⚠️ 不检查版本/模型下载状态 |
| **UI** | 仅"查看说明"链接 | 🔴 **无安装/更新/卸载/状态显示** |

### 8. API 端口

| 维度 | 现状 | 问题 |
|------|------|------|
| **检测** | `env/check` 用 socket.bind 测试 | ✅ |
| **自动切换** | 无 | ❌ 冲突时无自动 fallback |
| **UI** | 仅显示可用/占用状态 | ❌ 无手动修改端口功能 |
| **修改后生效** | 需重启整个应用 | ❌ 无单后端重启 |

---

## 二、系统设置界面现状

### SettingsModal.vue 结构

```
⚙️ 系统设置 (Modal 600px)
├── 🧩 组件状态 (3 模块卡片)
│   ├── Whisper 模型配置 → 打开 WhisperDrawer
│   ├── FFmpeg + ffprobe → 打开 FfmpegDrawer
│   └── LLM 配置 → 打开 LlmDrawer
├── 🔧 运行环境配置 (过滤后 11 项)
│   ├── Python / FFmpeg / Node.js / CUDA / Whisper / LLM /
│   │   磁盘空间 / FFprobe / VC++ Redist / API端口 / HF Token /
│   │   pyannote / 中文路径 / pip依赖
│   ├── 每项：状态图标 + 名称 + 提示 + 值
│   └── 修复按钮 (仅 4/14 项有 action)
└── 🔄 重新检查按钮
```

### 三个子 Drawer

| Drawer | 功能 | 缺失 |
|--------|------|------|
| **WhisperDrawer** | 模型列表/下载/切换/删除/进度 | ❌ 内置模型概念 / 批量操作 / 缓存清除 |
| **FfmpegDrawer** | 版本路径显示/检测/手动指定/安装/重置 | ❌ "手动指定"标注"功能开发中" / 无自定义版本上传 |
| **LlmDrawer** | Provider/Model/ApiBase/ApiKey/Timeout/Retries/Prompt | ✅ 相对完整 |

### 交互问题

| ID | 问题 | 影响 |
|----|------|------|
| B1 | 按钮异步时未全部 disable | ⚠️ 部分有 loading 但不够全面 |
| B2 | 危险操作无二次确认 | 🔴 删除模型无确认弹窗 |
| B3 | `env/check` 包含 FFprobe 独立项 | ⚠️ 与 FFmpeg 重复，应合并 |
| B4 | SettingsModal 只在用户手动打开时加载 | ⚠️ 首次启动无引导页 |
| B5 | `env/check` 每次都触发 LLM 测试和 HF whoami | ⚠️ 慢且不必要 |
| B6 | 模型路径显示 `~/.cache/whisper` | ❌ 实际路径是 `huggingface/hub`，误导用户 |

---

## 三、打包/分发现状

| 产物 | 方式 | 状态 |
|------|------|------|
| **开发模式** | `npm run dev` + `python src/api_server.py` + `npx electron .` | ✅ 工作 |
| **ZIP 便携版** | `build_portable.ps1` → 复制 src/scripts/ui/dist/tools/ffmpeg | ⚠️ 不含 Node.js/Python 内置 |
| **NSIS 安装版** | `installer.nsi` → 基于 portable 产物 | ❌ 无 VC++ 自动安装 / 无注册依赖 |
| **7-Zip SFX** | `build_sfx.ps1` → 7z.sfx 自解压 | ❌ 硬编码 `C:\Program Files\7-Zip\7z.sfx` |

**核心缺陷**：三种分发方式都无法在 99% 干净 Windows 上双击即用。用户需要：
- 安装 Python 3 + pip 依赖
- 安装 Node.js
- 安装 FFmpeg（部分场景）
- 下载 Whisper 模型（首次使用）

---

## 四、问题优先级汇总

### 🔴 P0 — 安全/阻塞

| ID | 问题 | 位置 |
|----|------|------|
| S-1 | config.yaml 含明文 API Key `sk-345f2d48...` | config.yaml L88 |
| S-2 | 分区后 99% 干净 PC 不可用 — 缺 Python/Node/模型 | 全局打包链 |

### 🟠 P1 — 功能完整性

| ID | 问题 |
|----|------|
| F-1 | HuggingFace Token 无 UI 输入框 |
| F-2 | pyannote 无安装/状态管理 UI |
| F-3 | API 端口无修改 UI 和自动切换 |
| F-4 | Whisper 无内置模型（首次需下载 1.6GB） |
| F-5 | 无首次启动引导 / 组件检测向导 |
| F-6 | Python 后端未打包（分发需用户装 Python） |
| F-7 | config.yaml 与 localStorage LLM 配置分裂 |

### 🟡 P2 — 交互质量

| ID | 问题 |
|----|------|
| U-1 | 删除模型无确认弹窗 |
| U-2 | FfmpegDrawer "手动指定" 功能未实现 |
| U-3 | 模型路径显示错误 (`~/.cache/whisper` vs 实际 HF cache) |
| U-4 | FFprobe 独立项与 FFmpeg 重复 |
| U-5 | config.yaml `paths.ffmpeg` 字段定义但未使用 |
| U-6 | 首次检测 LLM 测试消耗 API 配额 |
| U-7 | 无后台下载/断点续传 |
| U-8 | 磁盘空间仅显示，无警告阈值颜色 |

---

## 五、与用户要求的 Gap 分析

| 用户要求 | 当前状态 | Gap |
|---------|---------|-----|
| 内置 FFmpeg+ffprobe | ✅ 已有 `tools/ffmpeg/bin/` | 需确认打包时带入 + 内置路径优先 |
| 内置 Python 后端 | ❌ | 需 PyInstaller 打包 |
| VC++ 自动安装 | ❌ | 需 NSIS 脚本集成 |
| 内置 Whisper base 模型 | ❌ | 需下载并放入 resources/ |
| LLM Key 加密存储 | ❌ | 需迁移到用户目录 + 加密 |
| HF Token UI | ❌ | 需新增输入框 + 验证 |
| pyannote 一键安装 | ❌ | 需新增安装/卸载端点 |
| 端口自动切换 | ❌ | 需实现 5000→5001-5010 扫描 |
| 首次引导页 | ❌ | 需新增 WelcomeWizard |
| 磁盘空间警告 | ⚠️ 有显示无颜色 | 需增加 <5GB 红色 / <10GB 黄色 |
| 所有操作用反馈 | ⚠️ 部分缺失 | 需补确认弹窗+loading+toast |