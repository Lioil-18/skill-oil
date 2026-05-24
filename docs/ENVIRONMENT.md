# 环境要求与依赖配置

## 操作系统

| 项目 | 要求 |
|------|------|
| 操作系统 | Windows 10 22H2+ / Windows 11（x64 only） |
| PowerShell | ≥ 5.1（系统自带） |
| 长路径支持 | 推荐启用（见下文） |

### 启用长路径支持

```
注册表路径: HKEY_LOCAL_MACHINE\SYSTEM\CurrentControlSet\Control\FileSystem
键名: LongPathsEnabled
类型: DWORD (32-bit)
值: 1
```

## 必需依赖

| 依赖 | 最低版本 | 用途 | 自动安装 |
|------|---------|------|---------|
| FFmpeg | ≥ 6.0 | 视频编解码 | ✅ install_deps.ps1 |
| Python | 3.10 - 3.12 | ASR、帧分析、LLM | ❌ 手动安装 |
| Node.js | ≥ 20 LTS | Electron 前端 | ❌ 手动安装 |
| Visual C++ Redistributable | 2015-2022 | Python 包运行 | ❌ 手动安装 |

### FFmpeg 详细要求

来源：[gyan.dev Windows Full Build](https://www.gyan.dev/ffmpeg/builds/)

必须包含以下编码器和滤镜：

| 类型 | 名称 | 验证命令 |
|------|------|---------|
| 编码器 | libx264, libx265, aac | `ffmpeg -encoders` |
| 滤镜 | scale, fps, format, concat | `ffmpeg -filters` |

## Python 依赖

| 包 | 版本 | 用途 | 备注 |
|---|------|------|------|
| opencv-python | ≥ 4.8 | 帧提取、图像处理 | |
| scikit-image | ≥ 0.22 | SSIM 相似度 | |
| faster-whisper | ≥ 1.0 | 离线语音识别 | 首次运行下载模型 |
| pyannote.audio | ≥ 3.1 | 说话人分离 | 需 HuggingFace Token |
| paddleocr | ≥ 2.7 | OCR 字幕识别 | |
| openai | ≥ 1.0 | LLM 客户端 | 可选 |
| flask | ≥ 3.0 | API 服务器 | |
| flask-cors | ≥ 4.0 | CORS 支持 | |
| pypinyin | ≥ 0.49 | 中文拼音排序 | |

## GPU 加速配置（可选）

### FFmpeg 硬件编码

编辑 `config.yaml`：

```yaml
video:
  encoder_hw: "hevc_nvenc"  # NVIDIA
  # encoder_hw: "hevc_amf"  # AMD
  # encoder_hw: "hevc_qsv"  # Intel
```

### faster-whisper CUDA

```yaml
subtitle:
  device: "cuda"
  compute_type: "float16"
```

### pyannote.audio GPU

安装 PyTorch CUDA 版本：

```bash
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu121
```

## 磁盘空间

工作目录可用空间 ≥ 源文件总大小 × 4（含中间文件 + 输出）。

压缩编码耗时参考（1080p 10 分钟视频）：

| 编码方式 | 耗时 |
|---------|------|
| CPU libx265 preset=slow | 8-15 分钟 |
| NVENC hevc_nvenc | 30 秒 - 2 分钟 |
| CPU faster-whisper medium | 2-4 分钟 |