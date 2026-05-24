# Video Batch Toolkit — 安装指南

三种安装方式，从零技术到深度开发，各取所需。

---

## 方式 A：安装包（推荐普通用户）

最简单的安装方式，双击即可完成。

### 安装步骤

1. 从 [GitHub Releases](https://github.com/yourusername/video-batch-toolkit/releases) 下载 `VBT-Setup-vX.Y.Z.exe`
2. **Windows Defender 提示**：点击「更多信息」→「仍要运行」
3. 选择安装路径（默认 `C:\Program Files\VideoBatchToolkit`）
4. 点击「安装」，等待完成
5. 桌面上双击「Video Batch Toolkit」图标启动

### 卸载

- 开始菜单 → 设置 → 应用 → Video Batch Toolkit → 卸载
- 或运行 `C:\Program Files\VideoBatchToolkit\uninst.exe`

### SHA256 校验

```
certutil -hashfile VBT-Setup-vX.Y.Z.exe SHA256
```

---

## 方式 B：便携版（U 盘 / 无管理员权限）

解压即用，无需安装，不写入注册表。

### 步骤

1. 从 [GitHub Releases](https://github.com/yourusername/video-batch-toolkit/releases) 下载 `VBT-portable-vX.Y.Z.zip`
2. 解压到任意目录（请使用**纯英文路径**，避免中文路径兼容问题）
3. 双击 `启动VBT.bat`

### 首次启动说明

首次启动会自动执行以下操作（预计 5-10 分钟）：

- 创建 Python 虚拟环境
- 安装 Python 依赖（Flask, faster-whisper, openai 等）
- 检测 FFmpeg（缺失则自动下载）

这些操作仅在**首次启动**执行，后续启动 10 秒内完成。

### 卸载

删除解压目录即可，无残留。

---

## 方式 C：GitHub 命令行（开发者）

需要手动安装 Python 3.10+ 和 Node.js 20+。

### 一键安装

```powershell
# 克隆仓库
git clone https://github.com/yourusername/video-batch-toolkit.git
cd video-batch-toolkit

# 安装所有依赖（FFmpeg 自动下载）
powershell -ExecutionPolicy Bypass -File .\scripts\install_deps.ps1

# 启动
npm run dev
```

### 分步安装（适用于自定义配置）

```powershell
# 仅安装 FFmpeg
powershell -ExecutionPolicy Bypass -File .\scripts\install_ffmpeg.ps1

# 创建 Python 虚拟环境
python -m venv venv
venv\Scripts\pip install -r requirements.txt

# 安装 npm 依赖
cd ui && npm install && cd ..

# 构建前端（生产模式）
npm run build
```

### winget（即将上线）

```powershell
winget install VideoBatchToolkit
```

---

## 常见安装问题

### Windows Defender 阻止运行

程序使用开源的 Electron 框架打包，未购买商业代码签名证书（年费数千元）。

**解决方法**：

1. 双击后出现「Windows 已保护你的电脑」
2. 点击「更多信息」
3. 点击「仍要运行」

这不是病毒，你可以在 [GitHub](https://github.com/yourusername/video-batch-toolkit) 查看全部源代码。

### 安装卡在 pip install 不动

pip 从 PyPI 下载依赖，国内可能较慢。

```powershell
# 设置 pip 清华镜像
pip config set global.index-url https://pypi.tuna.tsinghua.edu.cn/simple
```

### "node: command not found"

便携版不需要 Node.js（Electron 已打包运行时）。

命令行方式需要手动安装：<https://nodejs.org/>（选择 LTS 版本）

### FFmpeg 下载失败

`install_deps.ps1` 会自动从 gyan.dev 下载 FFmpeg。如网络不通：

1. 访问 <https://www.gyan.dev/ffmpeg/builds/>
2. 下载 `ffmpeg-release-full.7z`
3. 解压到 `tools/ffmpeg/` 目录
4. 确保 `tools/ffmpeg/bin/ffmpeg.exe` 存在

---

## 环境要求

| 组件 | 最低版本 | 便携版是否包含 |
|------|---------|---------------|
| Windows | 10 22H2+ / 11 | — |
| Python | 3.10 - 3.12 | ✅ 便携版内置 |
| FFmpeg | 6.0+ Full Build | ✅ 自动下载 |
| Node.js | 20 LTS | ✅ Electron 内置 |
| VC++ Redist | 2015-2022 | ❌ 需手动安装 |
| 磁盘空间 | ≥10GB 可用 | — |

## 可选配置

### LLM API Key（AI 排序 + 文案优化）

编辑 `config.yaml`：

```yaml
llm:
  api_base: https://api.openai.com/v1
  api_key: "sk-xxxxxxxxxxxxxxxx"
  model: gpt-4o
```

支持所有 OpenAI 兼容 API（Ollama / LM Studio / 国产大模型等）。

### HuggingFace Token（说话人分离）

1. 访问 <https://huggingface.co/pyannote/speaker-diarization-3.1> → Accept
2. 访问 <https://huggingface.co/pyannote/segmentation-3.0> → Accept
3. 访问 <https://huggingface.co/settings/tokens> → Create Token
4. 填入 `config.yaml`：

```yaml
subtitle:
  hf_token: "hf_xxxxxxxxxxxxxxxxxxxxxxxxxx"
```

### GPU 加速（NVIDIA）

```yaml
subtitle:
  device: cuda
  compute_type: float16

video:
  encoder_hw: hevc_nvenc
```

需要 NVIDIA 驱动 + CUDA 12.1+。