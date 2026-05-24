# Video Batch Toolkit

Windows 本地视频智能批处理工具箱 — 离线优先、隐私安全的视频处理工具集。

## 功能模块

| 模块 | 功能 | 状态 |
|------|------|------|
| M1 | 视频合并与 H.265 无损压缩 | 🚧 开发中 |
| M2 | 视频参数自动检测与统一 | 🚧 开发中 |
| M3 | 智能排序 + 衔接智能裁切 | 🚧 开发中 |
| M4 | 语音文案提取与角色区分 | 🚧 开发中 |
| M5 | LLM 文案优化与分析 | 🚧 开发中 |
| M6 | 云盘文件浏览（前端原型） | 🚧 开发中 |

## 技术栈

| 层级 | 技术 |
|------|------|
| 前端 | Electron + Vue 3 + Vite |
| 视频引擎 | FFmpeg/FFprobe >= 6.0 Full Build |
| AI 引擎 | Python 3.10-3.12, faster-whisper, pyannote.audio, PaddleOCR |
| LLM | openai SDK, 支持 8 个提供商 |
| API | Flask/FastAPI (localhost:8787) |

## 快速开始

```bash
git clone https://github.com/yourusername/video-batch-toolkit.git
cd video-batch-toolkit
./scripts/install_deps.ps1
./scripts/setup.ps1
# 编辑 config.yaml，填写 LLM API Key（可选）
npm install && npm run dev
```

## 环境要求

- Windows 10 22H2+ / Windows 11 x64
- FFmpeg >= 6.0 (Full Build)
- Python 3.10-3.12
- Node.js >= 20 LTS
- PowerShell >= 5.1

## 项目结构

```
video-batch-toolkit/
├── ui/                    # Electron + Vue 3 前端
├── src/                   # 批处理/Python 核心脚本
│   ├── lib/               # Python 库（ASR/OCR/LLM/帧分析）
│   └── *.bat              # 批处理主流程
├── scripts/               # 安装/初始化脚本
├── docs/                  # 文档
└── workspace/             # 开发工作区
```

## 许可证

MIT License