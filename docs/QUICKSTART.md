# Quick Start — 5 分钟快速上手

## 第一步：克隆项目

```powershell
git clone https://github.com/yourusername/video-batch-toolkit.git
cd video-batch-toolkit
```

## 第二步：一键安装环境

以管理员身份运行 PowerShell，执行：

```powershell
.\scripts\install_deps.ps1
```

脚本会自动：
- 检测并安装 FFmpeg（如缺失自动下载）
- 创建 Python 虚拟环境
- 安装所有 Python 依赖（opencv、faster-whisper 等）
- 安装 npm 依赖

## 第三步：配置 LLM（可选）

编辑项目根目录下的 `config.yaml`：

```yaml
api_base: https://api.openai.com/v1
api_key: sk-your-key-here
model: gpt-4o
```

不配置 LLM 不影响核心视频处理功能。

## 第四步：启动

```powershell
npm run dev
```

首次启动会自动：
1. 启动 Python API 服务器（端口 5000）
2. 启动 Vite 开发服务器（端口 5173）
3. 打开 Electron 窗口

## 功能一览

| 标签页 | 功能 | 前置条件 |
|--------|------|---------|
| 合并压缩 | 批量合并 MP4 + H.265 压缩 | FFmpeg |
| 排序裁剪 | 智能排序 + 去头去尾 | FFmpeg |
| 文案提取 | 语音转文字 + 说话人识别 | faster-whisper |
| LLM 处理 | 文案优化 + 摘要生成 | LLM API Key |
| 云盘浏览 | 模拟网盘文件浏览 | 无需 |

## 下一步

- [环境配置详解](./ENVIRONMENT.md)
- [常见问题排查](./TROUBLESHOOTING.md)
- [完整部署指南](./DEPLOYMENT.md)