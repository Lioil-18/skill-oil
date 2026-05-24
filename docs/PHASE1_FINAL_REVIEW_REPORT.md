# Phase 1: 项目全局架构二次复核报告
> 时间：2026-05-20 04:22–04:45 GMT+8  
> 依据：全量通读目录结构、所有核心配置文件、后端入口、前端组件、打包脚本

---

## 1. 项目总览

| 维度 | 状态 |
|------|------|
| 前端 (Electron + Vue 3 + Naive UI) | ✅ 完整，15 个 Vue 组件 |
| 后端 (Python Flask, api_server.py) | ✅ 编译通过，50+ 路由 |
| 数据层 (SQLite + db.py / config_manager.py) | ✅ 新建完成，JSON→SQLite 迁移就绪 |
| 系统设置界面 (SettingsModal + 6 个 Drawer/Card) | ✅ 完整，全生命周期管理 |
| 打包脚本 (portable/SFX/NSIS/GitHub) | ⚠️ 存在硬编码路径和编码问题 |
| 初次安装体验 (WelcomeWizard) | ✅ 完整，首次启动自动引导 |

---

## 2. 核心执行链路核验

### 2.1 前后端启动链路
```
Electron main.js
  ├─ findPython() → 依次检测 tools/python/python.exe → system PATH → 验证版本
  │   ✅ 路径有效性验证完整
  ├─ startApiServer() → spawn('python', [api_server.py, '--port', ...])
  │   ✅ FFmpeg PATH 注入，VBT_DATA_DIR/VBT_OUTPUT_DIR 环境变量传递
  │   ⚠️ getApiPort() 仍读 config.yaml（非 user_config.json）
  ├─ waitForApi(20000ms) → 20s 轮询 /api/health
  │   ✅ 超时处理完整，失败展示错误弹窗
  └─ createWindow() → Vite dev(HMR) > dist/index.html > error HTML
      ✅ 三级降级策略
```

### 2.2 系统设置操作链路
```
SettingsModal (主面板)
  ├─ 6 个模块卡片 → 对应 6 个子组件
  │   ├─ WhisperDrawer (模型下载/切换/删除/缓存路径)
  │   ├─ FfmpegDrawer (版本/重置/清除缓存)
  │   ├─ LlmDrawer (LLM 配置/测试)
  │   ├─ HfTokenCard (HF Token 验证/保存/清除)
  │   ├─ PortCard (端口修改/检测/应用重启)
  │   └─ PyannoteCard (安装/更新/清除/进度轮询)
  │   ✅ 全部通过 IPC 桥接，独立 drawer 不阻塞主界面
  ├─ 运行环境配置 → 过滤后展示非组件的系统依赖项
  │   ✅ VC++ Redist / pip 依赖等提供一键修复
  └─ WelcomeWizard → 首次启动引导
      ✅ whisper 模型下载 + HF Token + LLM 三次引导
```

### 2.3 依赖加载链路
```
portable_start.bat
  ├─ 检测 tools/python/ → 系统 python
  ├─ FFmpeg PATH 注入
  ├─ venv 创建 + pip install -r requirements.txt
  ├─ npm install（如无 node_modules）
  └─ 启动 Flask API → 等待就绪 → 启动 Electron
  ⚠️ 便携版未预打包 Python/Node.js → 非真正"开箱即用"
```

---

## 3. 已识别遗漏与潜在问题（优先级分档）

### 🔴 P0 — 致命/安全（3 项）

| # | 问题 | 位置 | 影响 |
|---|------|------|------|
| P0-1 | **config.yaml 明文泄露 API Key** | `config.yaml:34` — `api_key: "sk-345f2d48cc6b4ea9be36f34cbe7bf9d7"` | 密钥泄露；Release ZIP 也包含此文件 |
| P0-2 | **build_sfx.ps1 硬编码绝对路径** | `scripts/build_sfx.ps1:1` — `$workDir = 'C:\Users\36434\...'` | 任何人拉代码后无法构建 SFX 安装包 |
| P0-3 | **config_manager.py DEFAULTS 浅拷贝污染** | `config_manager.py:80` — `cfg = dict(DEFAULTS)` | 嵌套 dict 被 _deep_merge 直接修改；多次 load_config() 后 DEFAULTS 被污染 |

### 🟠 P1 — 主功能异常（4 项）

| # | 问题 | 位置 | 影响 |
|---|------|------|------|
| P1-1 | **PortCard 改端口后只重载前端，未重启后端** | `PortCard.vue:58` — `window.vbt.window.reload()` | 端口改了 config 但 Flask 仍在旧端口运行 → 界面空白 |
| P1-2 | **main.js `getApiPort()` 仍读 config.yaml** | `main.js:67-76` — 正则匹配 config.yaml | 与 config_manager.py (user_config.json) 不一致，端口可能读错 |
| P1-3 | **NSIS 安装脚本中文字符乱码** | `installer.nsi` — 多处"启动VBT"显示为"VBT" | 开始菜单快捷方式名称显示错误 |
| P1-4 | **便携版未预打包 Python/Node.js** | `build_portable.ps1` — 只复制 src/ + ui/dist/ | "绿色版开箱即用"不实；用户需自装 Python + Node.js |

### 🟡 P2 — 体验缺陷（4 项）

| # | 问题 | 位置 | 影响 |
|---|------|------|------|
| P2-1 | **portable_start.bat 中文字符乱码** | `portable_start.bat` — `echo` 行全部乱码 | 用户看不懂启动日志 |
| P2-2 | **暂无 GitHub 终端安装脚本** | 仅见 build_portable.ps1/build_sfx.ps1/installer.nsi | 三种分发方式中"终端快捷部署"缺失 |
| P2-3 | **Release ZIP 包含已废弃 config.yaml** | `release/VBT-portable-v2.0.0/config.yaml` — 仍有 API Key | 发布包泄露密钥 |
| P2-4 | **无 electron-builder 配置** | ui/ 目录下无 electron-builder.yml/json | NSIS 脚本独立存在，无自动化打包链 |

### 🟢 P3 — 优化项（3 项）

| # | 问题 | 位置 | 影响 |
|---|------|------|------|
| P3-1 | **FfmpegDrawer "自定义上传"功能未实现** | FfmpegDrawer 标注"功能开发中" | UI 有按钮但不能用 |
| P3-2 | **VC++ Redist 自动安装未集成到 NSIS** | installer.nsi 无 install_vcredist 逻辑 | 首次安装用户需手动装运行库 |
| P3-3 | **`saveSubtitleConfig('')` 清除逻辑不精确** | app.js:121 — 空字符串≠none | HF token 清除后可能残留 |

---

## 4. 打包/发布配置复核（仅检查，不执行）

| 配置文件 | 语法 | 路径 | 跨主机 | 备注 |
|----------|------|------|--------|------|
| `build_portable.ps1` | ✅ OK | ✅ 相对 $PROJECT_ROOT | ✅ 跨主机 | 可在任意机器构建 |
| `build_sfx.ps1` | ❌ FAIL | ❌ 硬编码 C:\Users\36434\... | ❌ 只在本机运行 | **必须修** |
| `installer.nsi` | ⚠️ GBK编码 | ✅ 相对路径 | ✅ 跨主机 | 中文乱码；RequestExecutionLevel admin |
| `sfx-config.txt` | ✅ OK | ✅ 相对 | ✅ | 配置简单正确 |
| `portable_start.bat` | ⚠️ 中文乱码 | ✅ 相对 | ✅ 跨主机 | 依赖系统 Python/Node |
| `vite.config.js` | ✅ OK | ✅ 相对 base: './' | ✅ | 无问题 |

---

## 5. 三种分发方式状态矩阵

| 分发方式 | 配置脚本 | 状态 | 能否生成 | 跨主机运行 |
|----------|---------|------|----------|----------|
| ZIP 绿色版 | build_portable.ps1 | ✅ 可构建 | ✅ 能生成 | ⚠️ 需Python+Node |
| EXE 安装版 | installer.nsi + build_sfx.ps1 | ⚠️ SFX 硬编码路径 | ❌ 当前不能 | ✅ NSIS 跨主机 |
| GitHub 终端 | **不存在** | ❌ 缺失 | ❌ | ❌ |

---

## 6. 环境验证

| 命令 | 状态 |
|------|------|
| `python src\api_server.py --port 5000` | ✅ `api_server.py` 编译通过 |
| `npx electron .` (ui/) | ✅ `npm run dev` 通过 `concurrently vite + electron` |
| `npm run build` (ui/) | ✅ `dist/index.html` 已存在（hash: `index-BdA8kWS9.js`） |

---

## 7. 强化建议

1. **立即废弃 config.yaml**：改为全量使用 `user_config.json`（config_manager.py），config.yaml 仅保留 example 供手动参考
2. **删除暴露的 API Key**：`config.yaml` 和 `release/VBT-portable-v2.0.0/config.yaml` 都必须重写
3. **修复 build_sfx.ps1**：`$workDir` 改为 `Split-Path` 推断
4. **修复 config_manager.py 浅拷贝**：`dict(DEFAULTS)` → `deepcopy`
5. **PortCard 后端重启**：改为 IPC 调用 `window:restart-api` 或 shell kill + restart
6. **统一端口读取**：`main.js getApiPort()` 改为读取 `user_config.json`
7. **补充 GitHub 终端安装脚本**：create `scripts/install.ps1`（PowerShell 一键脚本）
8. **补充 electron-builder 配置**：自动化 NSIS 打包链
9. **NSIS 编码修复**：另存为 UTF-8 with BOM
10. **便携版补全**：可选将 portable Python + Node embedded 纳入打包选项

---

## 8. 等待确认

⬆️ **以上为 Phase 1 全局架构二次复核的完整报告。**  
是否确认无误，进入 Phase 2（分模块深度复核扫描）？请回复 **"继续"**。