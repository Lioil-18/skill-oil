# Video Batch Toolkit — 卸载指南

---

## 安装包用户（VBT-Setup-*.exe）

### 方法 1：Windows 设置

1. 打开「设置」→「应用」→「已安装的应用」
2. 搜索「Video Batch Toolkit」
3. 点击「卸载」

### 方法 2：开始菜单

1. 开始菜单 → Video Batch Toolkit → Uninstall

### 方法 3：直接运行卸载程序

```
C:\Program Files\VideoBatchToolkit\uninst.exe
```

### 残留文件清理

卸载程序会删除以下内容：

- ✅ 程序文件（`C:\Program Files\VideoBatchToolkit\`）
- ✅ 开始菜单快捷方式
- ✅ 桌面快捷方式
- ✅ 注册表项

以下目录**不会被删除**（保护用户数据）：

- `C:\Program Files\VideoBatchToolkit\output\` — 视频处理输出
- `C:\Program Files\VideoBatchToolkit\data\` — 历史记录
- `C:\Program Files\VideoBatchToolkit\logs\` — 日志文件
- `C:\Program Files\VideoBatchToolkit\config.yaml` — 你的配置文件

如需彻底清理，卸载后手动删除整个安装目录。

---

## 便携版用户（VBT-portable-*.zip）

直接删除解压目录即可，无任何残留。

便携版：
- ❌ 不写入注册表
- ❌ 不创建快捷方式
- ❌ 不修改系统设置

---

## GitHub / 命令行用户

删除克隆的仓库目录即可：

```powershell
Remove-Item -Recurse -Force C:\path\to\video-batch-toolkit
```

Python 依赖安装在虚拟环境中，删除目录即清理所有安装内容。

如需清理 pip 全局缓存：

```powershell
# 清理 HuggingFace 模型缓存
Remove-Item -Recurse -Force ~/.cache/huggingface

# 清理 Whisper 模型
# 模型默认位置：%USERPROFILE%\.cache\huggingface\hub\
```

---

## 故障排查

### 卸载后重新安装报错

如果卸载后重新安装时提示"已安装"，说明注册表残留：

```powershell
# 以管理员运行，删除残留注册表
Remove-Item -Path "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Video Batch Toolkit" -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item -Path "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\VBT.exe" -Recurse -Force -ErrorAction SilentlyContinue
```

### 端口 5000 被占用

如果卸载后新安装的应用无法启动（端口冲突），可能是旧进程未关闭：

```powershell
# 查找占用 5000 端口的进程
netstat -ano | findstr "5000"

# 强制终止（替换 PID）
taskkill /f /pid <PID>
```

### Whisper 模型占用大量磁盘空间

模型下载到 `%USERPROFILE%\.cache\huggingface\hub\`，卸载不自动清理。

- tiny: 39 MB
- base: 74 MB
- small: 244 MB
- medium: 769 MB
- turbo: ~800 MB
- large-v3: 1.55 GB

如需清理，手动删除对应模型目录。