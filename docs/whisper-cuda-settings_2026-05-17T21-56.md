# Whisper 模型管理 & CUDA 切换 — 实现报告

**时间**: 2026-05-17 21:27-21:56 GMT+8
**状态**: ✅ 全部完成并验证

## 新增
- `src/lib/whisper_manager.py` — 集中式模型管理器（注册表、下载跟踪、CUDA检测、设备切换）
- 6 个 API 端点：whisper models/switch/progress/reset + cuda status/switch
- 6 个 IPC 绑定（preload.js + main.js）
- App.vue 设置弹窗双标签改造

## 验证
- Vite build: 21 modules, 3.29s ✓
- 所有 GET 端点返回正确数据
- 模型切换到 turbo: 下载+加载 100% 完成
- CUDA 检测: 正确返回本机状态 (cuda=False)

## 关键架构决策
- WhisperManager 使用模块级单例（`get_manager()`）
- 模型下载由 faster-whisper 内部处理，WhisperManager 管理状态轮询
- 进度轮询由前端 1s 间隔 setInterval 驱动
- 设备切换后自动强制重新加载模型
- whisper_config.json 持久化用户配置（模型名、设备）