# 完整部署指南

## 从零开始部署（预计 15 分钟）

### 1. 克隆仓库

```powershell
git clone https://github.com/yourusername/video-batch-toolkit.git
cd video-batch-toolkit
```

### 2. 安装环境依赖

以管理员身份运行 PowerShell：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install_deps.ps1
```

脚本将自动：

1. 开启 PowerShell 脚本执行权限
2. 检测 Visual C++ Redistributable
3. 检测 Python 3.10+（未安装则提供下载指引）
4. 检测/自动下载 FFmpeg（安装到 `tools/` 目录）
5. 创建 Python 虚拟环境并安装依赖
6. 检测 Node.js v20+ LTS
7. 安装 npm 依赖

### 3. 配置

```powershell
# 复制示例配置
copy config.yaml.example config.yaml

# 编辑配置（可选 — LLM API Key）
notepad config.yaml
```

`config.yaml` 关键字段：

```yaml
# LLM 配置（可选，不配不影响视频处理）
llm:
  api_base: https://api.openai.com/v1
  api_key: ""        # 填写你的 API Key
  model: gpt-4o

# GPU 加速（可选）
video:
  encoder_hw: ""     # hevc_nvenc / hevc_amf / hevc_qsv

# Whisper
subtitle:
  model: medium      # tiny/small/medium/large-v3
  device: cpu        # cuda (GPU) 或 cpu
  hf_token: ""       # HuggingFace Token（说话人分离需要）
```

### 4. 运行

```powershell
# 开发模式（前端热更新）
npm run dev

# 仅 API 服务器
python src\api_server.py

# 生产构建
npm run build
```

## Whisper 模型下载

首次运行语音提取功能时，faster-whisper 会自动下载模型。建议在执行任何语音处理前先手动触发下载：

```powershell
python -c "from faster_whisper import WhisperModel; WhisperModel('medium', device='cpu', compute_type='int8')"
```

| 模型 | 大小 | 中文准确率 |
|------|------|-----------|
| tiny | 39 MB | 70% |
| base | 74 MB | 80% |
| small | 244 MB | 88% |
| medium | 769 MB | 93% |
| large-v3 | 1.55 GB | 96% |

## 说话人分离配置

1. 访问 <https://huggingface.co/pyannote/speaker-diarization-3.1> → 接受用户协议
2. 访问 <https://huggingface.co/pyannote/segmentation-3.0> → 接受用户协议
3. 前往 <https://huggingface.co/settings/tokens> → 创建 Access Token
4. 填入 `config.yaml` 的 `subtitle.hf_token` 字段

## GitHub Release 发布

```powershell
# 打 tag 触发 Release CI
git tag v1.0.0
git push origin v1.0.0
```

GitHub Actions 将自动：
1. 构建前端（Vite）
2. 打包 Electron（electron-builder）
3. 创建 Release 并上传 `setup.exe` + `portable.exe`

## 目录结构

```
video-batch-toolkit/
├── src/
│   ├── lib/         # Python 核心库（14 个文件）
│   ├── *.bat        # 批处理串联脚本
│   ├── api_server.py    # Flask API 服务器
│   ├── ipc_bridge.js    # Electron IPC 桥接
│   ├── electron/    # Electron 主进程
│   └── renderer/    # Vue 3 前端组件
├── scripts/         # 安装和部署脚本
├── prompts/         # LLM prompt 模板
├── docs/            # 文档
├── output/          # 处理输出目录
└── tools/           # FFmpeg 等外部工具