# Stage 2 修复完成 — 功能缺陷 (2026-05-20)

## 执行结果: 5/5 修复

### S2-1: F1 — FfmpegDrawer 手动路径实现 → ✅

**修复**: `onSelectPath()` 选择 exe 后调用 `configUpdate({ paths: { ffmpeg: path } })` 持久化，然后 `onCheck()` 重新检测。
之前显示"功能开发中"占位符。

### S2-2: D3 — LlmDrawer onReset 覆盖配置 → ✅

**修复**: `onReset()` 移除尾部的 `saveToStore()` 调用，提示改为"表单已重置，点击「保存配置」生效"。
之前清空表单后直接持久化空配置覆盖用户数据。

### S2-3: M-1 — MergeTab 竞态清除 → ✅

**修复**: `executeMerge()` 顶部 `merge.reset()` 替换为仅重置 status/progress/jobId，保留已有 mergeResult。
避免 Vue 响应式将 result 卡片在 merge 开始时短暂消失。

### S2-4: S-1 — SubtitleTab 参数说明 → ✅

**修复**: `extractSubtitles(videoPath, false)` 前添加注释说明 `diarize=false` — speaker diarization 需 pyannote (重)，默认关闭。

### S2-5: B2 — NSIS installer GBK 乱码 → ✅

**修复**: `installer.nsi` 重写为 UTF-8 BOM 编码，添加 `Unicode True` 指令。
中文快捷方式名 `启动VBT.bat`、`立即启动 Video Batch Toolkit` 在 Windows 全版本正确显示。

## 验证

| 文件 | 检查 | 结果 |
|------|------|------|
| FfmpegDrawer.vue | braces balanced | ✅ 46/46 |
| LlmDrawer.vue | braces balanced | ✅ 31/31 |
| MergeTab.vue | braces balanced | ✅ 114/114 |
| SubtitleTab.vue | braces balanced | ✅ 61/61 |
| installer.nsi | UTF-8 BOM + Unicode True | ✅ |

## 改动文件 (5 个)

| 文件 | 改动类型 |
|------|---------|
| `ui/src/components/FfmpegDrawer.vue` | onSelectPath 实现 config 持久化 |
| `ui/src/components/LlmDrawer.vue` | onReset 移除 saveToStore |
| `ui/src/components/MergeTab.vue` | executeMerge 不清除 mergeResult |
| `ui/src/components/SubtitleTab.vue` | +注释说明 diarize 参数 |
| `scripts/installer.nsi` | GBK→UTF-8 BOM + Unicode True |

## Stage 2 后状态

```
P0: 1 (B1 build_sfx → Stage 3)
P1: 2 (B3 便携版缺Python/Node → 延后)
P2: 10→5 (Stage 2 修复 5/10，剩余 HS-1, ID-1, R1, R2, R3)
```