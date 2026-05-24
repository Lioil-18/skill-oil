# 第一阶段报告：项目全局架构梳理与架构确认

## 项目概述

| 属性 | 值 |
|------|-------|
| 项目名称 | Video Batch Toolkit (VBT) |
| 版本 | 2.0.0 |
| 技术栈 | Electron 28 + Vue 3 + Naive UI + Python Flask + FFmpeg + Whisper |
| 项目路径 | `C:\Users\36434\.qclaw\workspace\video-batch-toolkit` |
| 构建产物 | dist/ (Electron前端), release/ (便携版) |
| 核心功能 | 视频合并、H.265压缩、AI排序、字幕提取、音频提取、元信息绑定 |

---

## 1. 项目目录结构

```
video-batch-toolkit/
├── .github/workflows/       # CI/CD发布流水线
│   ├── ci.yml  
│   └── release.yml         # GitHub Release 自动发布
├── ui/                    # Electron + Vue 3 前端
│   ├── electron/
│   │   ├── main.js        # 主进程（11.5KB）
│   │   └── preload.js     # 安全API桥接（3.6KB）
│   ├── src/
│   │   ├── App.vue       # 主应用组件
│   │   ├── main.js       # Vue入口
│   │   ├── stores/
│   │   │   ├── app.js    # 全局状态（LLM、录音、日志）
│   │   │   └── merge.js   # 合并状态（文件、进度）
│   │   └── components/
│   │       ├── MergeTab.vue              # 核心合并功能
│   │       ├── SettingsModal.vue         # 系统设置
│   │       ├── WhisperDrawer.vue        # 模型管理
│   │       ├── FfmpegDrawer.vue         # FFmpeg设置
│   │       ├── LlmDrawer.vue           # LLM配置
│   │       ├── GlobalProgressBar.vue    # 进度条
│   │       ├── SubtitleTab.vue
│   │       ├── FileRecordsTab.vue
│   │       ├── CloudDriveTab.vue
│   │       ├── FileSourceCard.vue
│   │       └── ...
│   ├── dist/                         # Vite构建产物
│   └── package.json                  # Electron依赖
├── src/                     # Python后端（Flask API）
│   ├── api_server.py        # 主体（84KB，含所有REST接口）
│   ├── lib/                # 核心库
│   │   ├── hash_store.py    # MD5/SHA256计算+关联
│   │   ├── meta_bindings.py # 元信息哈希绑定
│   │   ├── ffprobe_reader.py# 视频参数读取
│   │   ├── whisper_manager.py# Whisper模型管理
│   │   ├── llm_client.py   # LLM客户端
│   │   ├── voice_extractor.py# 音频提取
│   │   ├── smart_sorter.py # 智能排序
│   │   ├── llm_optimizer.py
│   │   ├── llm_summarizer.py
│   │   ├── subtitle_aligner.py
│   │   ├── prompt_manager.py
│   │   ├── asr_pipeline.py
│   │   ├── diarization_pipeline.py
│   ├── *.bat               # 主流程脚本
│   └── thumbnail.py
├── scripts/                # 构建脚本
│   ├── build_portable.ps1  # 便携版ZIP打包
│   ├── build_sfx.ps1       # 7-Zip SFX安装包
│   ├── install_deps.ps1   # 依赖安装
│   ├── install_ffmpeg.ps1   # FFmpeg内嵌安装
│   └── portable_start.bat  # 便携启动脚本
├── tools/                  # 内置工具
│   └── ffmpeg/bin/         # FFmpeg二进制品（95MB）
├── data/                  # 数据存储
│   ├── hashes.json         # 文件哈希（MD5/SHA256）
│   └── meta_bindings.json # 元信息绑定
├── output/                # 处理输出目录
├── logs/                  # 日志目录
├── config.yaml            # 主配置文件
├── requirements.txt     # Python依赖
└── package.json        # Electron配置
```

---

## 2. 核心执行链路

### 2.1 应用启动链路
```
启动顺序：
① Electron main.js: startApiServer()
②   ├→ 查找Python（优先级：bundled → system PATH）
③   └→ 启动 Flask API (api_server.py --port 5000) 
④ Electron BrowserWindow: 加载Vite dev server 或 dist/index.html
⑤ Frontend: 连接 http://127.0.0.1:5000/api/health
⑥ UI就绪 → 用户操作入口
```

### 2.2 视频合并流程
```
用户导入文件 → 列表管理 → 去重检查（可选）→ 参数统一（可选）
     ↓                                          
merge-all API → 
① gather: 获取文件列表 + hash
② sort_order: 手动排序 | 智能排序 | AI排序
     ↓
③ merge: ffmpeg concat | 编码H.265 + CRF
     ↓
④ output: 输出到 VBT_Output/
```

### 2.3 AI排序链路
```
extract-audio → extract-subtitles → transcribe-text → LLM排序 → 执行排序
  (Whisper)   (Whisper)      (Whisper)      (DeepSeek)
```

### 2.4 元信息与哈希绑定
```
文件导入
    ↓
compute_and_store(filepath) → hash_store.py → data/hashes.json
    ↓
bind_meta(filepath) → meta_bindings.py → data/meta_bindings.json
    ↓
{MD5, FileInfo, MetaInfo} 一一对应
```

---

## 3. 已识别的潜在问题点与高风险模块

### 3.1 主进程模块（ui/electron/main.js）

| 问题 | 描述 | 风险等级 |
|------|------|--------|
| IPC重复注册潜在 | 多个ipcMain.handle可能在热重载时重复注册，需在生产环境验证 | P2 |
| API端口硬编码 | `--port 5000` 硬编码，需与config.yaml端口一致 | P3 |
| GPU参数缺失 | GPU加速开关无持久化，每次启动重置为默认值 | P2 |
| 状态全局同步 | 没有IPC之外的状态同步机制，多窗口不同步 | P2 |
| 异常覆盖不足 | main.js缺少顶层异常捕获，崩溃时无日志 | P2 |
| 窗口缩放适配 | minWidth/minHeight固定，未考虑高分屏缩放 | P3 |

### 3.2 前端UI渲染模块

| 问题 | 描述 | 风险等级 |
|------|------|--------|
| Pinia状态持久化 | LLM配置写入localStorage，没有密码加密 | P3 |
| 日志内存泄漏 | MAX_LOGS=500但未做虚拟滚动，长时间运行会卡顿 | P2 |
| 文字溢出 | 某些按钮/提示区域未做overflow:hidden | P2 |
| 控制台警告 | 多个组件使用deprecated API | P3 |
| 布局错乱 | 分辨率低于960px时左侧栏溢出 | P3 |

### 3.3 后端模块（src/api_server.py）

| 问题 | 描述 | 风险等级 |
|------|------|--------|
| 端口占用检测 | Flask默认5000，与config.yaml的8787不一致 | P1 |
| FFmpeg超时 | 超时时间写死在_run_cmd，需可配置 | P3 |
| Whisper内存 | 大模型加载后内存未释放 | P2 |
| _kill_tree | 仅Windows实现，跨平台需补充 | P3 |
| LLM并发 | 多请求共享client，无并发池管理 | P2 |
| 日志泄漏 | REQ_LOG无限增长，需自动轮转 | P2 |

### 3.4 打包模块（scripts/）

| 问题 | 描述 | 风险等级 |
|------|------|--------|
| 7-Zip SFX | 需要7-Zip安装在宿主机 | P3 |
| 打包路径 | 硬编码 `C:\Program Files\7-Zip\7z.sfx` | P3 |
| 权限问题 | 创建目录无管理员权限检测 | P3 |
| 中文路径 | portable_start.bat使用GBK编码 | P2 |
| config.yaml | 复制示例而非自动创建 | P3 |

### 3.5 边界场景

| 问题 | 描述 | 风险等级 |
|------|------|--------|
| 空文件 | hash_compute遇到0字节文件会静默失败 | P2 |
| 超长视频 | 大于4小时视频的duration计算可能有误差 | P3 |
| 格式兼容 | 仅支持常见的8种视频格式 | P3 |
| 断网 | LLM在线API无法处理离线场景 | P2 |
| 模型缺失 | Whisper未下载时无优雅降级 | P2 |
| 批量并发 | 同时处理>10个文件可能OOM | P2 |

---

## 4. 打包与发布风险点

### 4.1 当前打包方式
| 类�� | 脚本 | 产出 |
|------|------|------|
| 便携ZIP | build_portable.ps1 | VBT-portable-v2.0.0.zip |
| 安装EXE | build_sfx.ps1 | VBT-Setup-v2.0.0.exe |

### 4.2 风险清单

| 风险 | 描述 | 建议 |
|------|------|------|
| 杀毒误报 | Electron + Pyinstaller常有误报 | 添加签名或代码签名 |
| 中文路径 | 7-Zip SFX对中文路径兼容性问题验证 | 测试多种路径 |
| 权限提升 | UAC提示可能会吓退用户 | 改为按需提升 |
| 路径依赖 | portable_start.bat使用`%~dp0`相对定位 | 持续验证 |
| 更新机制 | 无增量更新，每次全量发布 | 预留升级接口 |
| 配置文件迁移 | 重装会覆盖config.yaml | 用户目录存储 |

---

## 5. 确认要点

请您确认以下问题后再进入第二阶段：

1. **端口冲突** API默认5000但config.yaml中配置的端口是8787，是否有意为之？
2. **现有已知问题** 是否还有其他已知但未记录在此报告的问题？
3. **新主机部署** 是否需要在完全无环境的全新Windows电脑上测试？
4. **数据库设计** 对于第五阶段的MD5数据库，是否有特定的结构要求？

---

*报告生成时间：2026-05-19 22:42*