# 常见问题排查

## .bat 脚本中文乱码

**现象**：批处理脚本运行时中文显示为乱码

**解决**：脚本已使用 GBK 编码保存，确保系统代码页支持中文。

如果仍乱码，在脚本第一行添加或确认：

```batch
chcp 65001 >nul 2>&1
```

## FFmpeg 相关

### "ffmpeg not found" 或 "不是内部或外部命令"

**方案 A**（推荐）：运行 `.\scripts\install_deps.ps1` 自动下载安装到 `tools/` 目录。

**方案 B**：手动安装

1. 下载 Windows Full Build：<https://www.gyan.dev/ffmpeg/builds/>
2. 解压到 `C:\video-batch-toolkit\tools\`
3. 确保 `tools\ffmpeg.exe` 和 `tools\ffprobe.exe` 存在

### "Unknown encoder 'libx265'"

问题：FFmpeg 版本不完整，缺少 H.265 编码器。

解决：下载 **Full Build** 而非 Essentials Build。

验证：`ffmpeg -encoders | findstr x265`

### concat 合并失败 / 输出花屏

**原因**：视频参数不一致（分辨率、帧率、编码格式等）。

**解决**：先使用"排序裁剪" → "统一参数"功能，再进行合并。

### 音频不同步

**原因**：concat demuxer 对 VFR（可变帧率）视频不友好。

**解决**：使用"统一参数"功能将 VFR 转为 CFR（30fps）。

## Python 相关

### "No module named 'xxx'"

```powershell
.\venv\Scripts\activate
pip install -r requirements.txt
```

### faster-whisper 模型下载卡住

模型从 HuggingFace 下载，国内可能较慢。

**方案 A**：设置镜像

```powershell
$env:HF_ENDPOINT="https://hf-mirror.com"
```

**方案 B**：手动下载模型

从 <https://huggingface.co/Systran> 下载对应模型文件，放入：

```
C:\Users\<用户名>\.cache\huggingface\hub\
```

### pyannote.audio 报 "401 Unauthorized"

1. 确认已在 HuggingFace 接受两个模型协议
2. 确认 Token 有效
3. Token 格式：`hf_xxxxxxxxxxxxxxxxxxxxxxxxxx`

### PaddleOCR 首次运行慢

PaddleOCR 首次运行会下载模型文件（约 100MB），后续运行正常。

## Electron / 前端相关

### npm run dev 报错

**检查**：

```powershell
npm install           # 重新安装依赖
node --version        # 确认 ≥ v20
npm --version         # 确认 ≥ 10
```

### Electron 窗口白屏

原因：Vite 开发服务器未启动。

解决方法：

1. 确保 `npm run dev` 而非 `electron .`
2. 等待 Vite 启动（终端显示 `http://localhost:5173`）

### API 服务器连接失败

**状态指示灯**：右上角 🔴 = 未连接，🟢 = 已连接。

**排查**：

```powershell
# 手动启动 API 确认无报错
python src\api_server.py

# 测试健康检查
curl http://127.0.0.1:5000/api/health
```

## 性能相关

### 编码速度过慢

1. 使用 GPU 编码：`config.yaml` 中 `video.encoder_hw: "hevc_nvenc"`
2. 降低质量设置：CRF 从 18 改为 23
3. 使用 faster preset：`medium` → `faster`

### 内存不足

- 关闭其他程序释放内存
- Whisper 模型从 `medium` 降为 `small`
- 处理完一个文件后再处理下一个（不要并行）

### 磁盘空间不足

工作目录需要 **源文件总大小 × 4** 的可用空间。可清理 `output/` 目录释放空间。

## 其他问题

### 长路径错误

Windows 默认路径长度限制为 260 字符。

**解决**：启用长路径支持

```
注册表路径: HKLM\SYSTEM\CurrentControlSet\Control\FileSystem
LongPathsEnabled = 1
```

### 共用 GPU 显存不足

同时运行多个 GPU 任务（FFmpeg NVENC + Whisper CUDA）可能超出显存。

**解决**：

- 串行执行而非并行
- Whisper 使用 CPU 模式

### 提交 Issue

遇到未列出的问题，请到 GitHub Issues 提交：

<https://github.com/yourusername/video-batch-toolkit/issues>

提交时请附带：

1. 操作系统版本
2. FFmpeg 版本：`ffmpeg -version`
3. Python 版本：`python --version`
4. 错误日志
5. 复现步骤