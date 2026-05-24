# Phase 3 深度分析: 交互流程与用户体验 — 全面评估报告

**阶段:** P3 v2 (深度扩展)
**日期:** 2026-05-24 04:30
**审查范围:** 全部 17 个 Vue 组件 + 2 个 Pinia Store + App.vue 主窗口
**前置:** P1 (依赖链) + P2 (业务逻辑) 已确认

---

## 总览: 问题分层模型

P3 审查按 "用户接触面" 分层，从外到内评估每个交互层:

```
用户接触面层级:
  L1 主窗口      → App.vue (48 行顶部栏 + 日志区 + 主内容区 + 全局浮动层)
  L2 核心操作区  → MergeTab + FileSourceCard (合并流程 90% 的操作)
  L3 辅助功能区  → SubtitleTab / DataRelationDrawer / FileRecordsTab / CloudDriveTab
  L4 设置与配置  → SettingsModal + 6 个子抽屉 + WelcomeWizard
  L5 任务反馈    → TaskProgressBar + 日志系统 + 结果卡片
  L6 状态管理    → merge.js + app.js + localStorage/backend config
```

---

## L1: 主窗口层 (App.vue) — 7 个发现

### L1-1: 单 Tab 界面 — 字幕面板无处可去 🔴

```javascript
// app.js store
tabs: [
  { id: 'merge',    label: '视频合并' },
  { id: 'subtitle', label: '字幕处理' },
]
activeTab: ref('merge')
```

```html
<!-- App.vue: 只渲染了 MergeTab, 无 tab 切换 -->
<div class="content"><MergeTab /></div>
```

**实际表现:** Store 定义了 `merge` 和 `subtitle` 两个 Tab，但 App.vue **硬编码只渲染 MergeTab**。SubtitleTab.vue 组件存在但无法通过任何路径到达。

**后果:** 用户无法在独立面板中进行字幕提取→文案优化，这个功能完全不可用。
**严重性: 🔴 P1** — 这是一个 2048 行代码的白费。

### L1-2: CUDA 开关状态孤岛 🟡

```javascript
// App.vue (顶部 bar)
const cudaAvailable = ref(false)
const cudaEnabled = ref(false)
onMounted(() => { checkCuda(); ... })

// SettingsModal (右侧抽屉)
const gpuSummary = ref({ device: 'cpu', cudaAvailable: false })
```

**问题:** App.vue 的 `cudaAvailable` / `cudaEnabled` 和 SettingsModal 的 `gpuSummary` 是两套独立状态。用户在设置中切换 GPU 后，顶部栏的开关不会同步更新。

**严重性: 🟡 P2**

### L1-3: 日志栏外点击消失 — 过于脆弱 🟡

```javascript
function onDocumentClick(e) {
  // 点击日志区外部任何地方 → 日志收起
  if ((log && log.contains(e.target)) || (bar && bar.contains(e.target))) return
  showLogBar.value = false
}
```

**问题:** 用户查看日志时，点击内容区任何地方日志立即消失。典型的 "我要看日志同时操作界面" 场景不可用。

**严重性: 🟡 P2**

### L1-4: 日志预览只显示最后 3 条 🟡

日志收起状态下 preview 只渲染 `logs.slice(-3)`。50 条日志时，用户只能看到最后 3 条。没有 "有新日志" 的视觉提示（badge/闪烁/高亮）。

### L1-5: 开发信息全局可见 ⚠️ P3

左下角固定显示: "开发者：lio | wx: offon-ai01 | Tel: 18610989273 | Email: 20.lioilioil.08@gmail.com"

这是个人联系方式，不应该在公开发布的桌面应用中显示。存在隐私泄露风险。

### L1-6: 窗口控制按钮暴露底层能力 ⚠️ P3

右下角: 新建窗口 / 刷新 / 强制刷新 / 开发者工具。这些按钮对普通用户没有意义，可能误导用户"刷新=好了"。

### L1-7: 无响应式断点 — 固定 100vh Flex 布局 🟡

`height: 100vh` 硬编码。窗口缩小到 <800px 时 MergeTab 的 4 列 Grid 布局会严重挤压。

---

## L2: 核心操作区 (MergeTab + FileSourceCard) — 15 个发现

### L2-1: 文件添加 → 元信息不自动展示 🔴

**确认 P1-GAP1.1 → P2-F8.1 → P3-U2.1 完整链条:**

```
添加文件后:
  自动:
    ✅ computeHashes (300ms debounce) → MD5/SHA256 计算
    ✅ metaBind → 写入数据库 files + metadata 表
  
  不自动:
    ❌ 分辨率不显示在文件列表中
    ❌ 帧率不显示
    ❌ 时长不显示
    ❌ 编码格式不显示
    ❌ 创建时间不显示
  
  须手动:
    🔘 点击 📋元信息 按钮 → 弹出 modal 表格才看到
```

**根本原因:** `metaData` 是 FileSourceCard 的本地 ref，通过 `onLoadMeta()` 手动填充。添加文件时从未调用 `onLoadMeta()`。

**严重性: 🔴 P1**

### L2-2: 去重开关设计缺陷 🔴

`dedupCheck` 默认值 `false`，位于参数区底部:
```
CRF 质量: ████████████░
编码预设: [ medium  ▼ ]
视频编码器: [ libx264 ▼ ]
输出名称: [ merged_output  ]
[▶ 开始合并]

[⬜] 分辨率/帧率统一   ← 上方
[⬜] 去重核验           ← 默认为 OFF
```

**问题强化链:**
1. 文字 "去重核验" 不传达 "不开就跳过重复检测" 的语义
2. 无 tooltip 解释
3. 无视觉反馈 (开启后文件列表中的重复项不标注)
4. 位于非自然阅读流末尾
5. 与 "分辨率/帧率统一" 视觉效果完全相同 — 暗示同等重要性，但后者实际上不会导致数据丢失

**严重性: 🔴 P1**

### L2-3: 合并前无磁盘空间检查 / 无输出大小预估 🟡

```javascript
// executeMerge: 无任何预检查
async function executeMerge(sortOrder) {
  // 直接进入合并
  const startResp = await window.vbt?.api.mergeAll(payload)
  // ...
}
```

用户选择 20 个 4K 视频合并时:
- 无预估输出文件大小
- 不检查磁盘剩余空间
- 合并 10 分钟后失败 "No space left on device" → 白白等待

### L2-4: 音频提取 sidebar 操作无关联性提示 🟡

FileSourceCard 侧栏的 🎵提取音频 和 📝提取文案 两个 popover 按钮:
- 它们操作**所有文件** (批量)
- 用户不知道这些操作是 AI 排序的**前置条件**
- 用户不知道 AI 排序会**自动执行相同操作**

**建议:** 应该显示依赖关系: "AI 排序需要先提取音频+转写字幕 → 点击 ⚡ 一键准备"

### L2-5: sortOrder 仅凭 path 无文件对象 — 排序依赖文件名字符串 🟡

```javascript
// merge.js
sortOrder: ref([])  // 字符串数组，非文件对象

// FileSourceCard: 排序通过文件名
function _sortGeneral(paths) {
  return paths.slice().sort((a, b) => {
    // 通过 _dirOf(a), _getCreated(a) 等方式提取元数据
    // 但元数据来自 metaData.value[a]，可能在排序时还不存在
    // → 自动调用 _fetchMetaSilent() 重新获取
  })
}
```

如果文件被移动或重命名，sortOrder 中的旧路径仍然存在 — 排序/去重操作基于一个过期的引用。

### L2-6: AI 排序无阶段进度 🔴 P2.5

```javascript
async function onAiSort() {
  const progress = _startProgress('AI 排序: 提取音频+转写', 15 * 5)
  // 调用 llmSort() 返回后 progress.done()
}
```

`_startProgress` 的进度值是**时间估算** (`estimatedSec * 0.85`)，每秒仅增加 1.7%。用户看到的进度条在 5-10 分钟内缓慢递增，无法知道实际处于哪一步。

**后端实际上分了 5 步:**
1. 逐个提取音频 (per-file)
2. 逐个转写文字 (per-file)
3. 收集所有文案
4. 构建 LLM Prompt
5. LLM 分析 + 返回排序

**前端只显示 1 步。** 无法安抚用户 "为什么还没完成"。

**严重性: 🔴 P2.5** — 直接影响用户信任度

### L2-7: merge.js reset() 不保留去重结果 🟡

```javascript
// merge.js
function reset() {
  jobId.value = null; mergeProgress.value = 0
  mergeStatus.value = 'idle'; mergeResult.value = null
}

// ❌ 不重置:
// - files, sortOrder (保留, 正确)
// - mergeConfig (保留, 正确)
// - app.dedupRemoved (不同 store, 不重置)
```

合并完成后，用户如果想重新开始合并同一组文件，`app.dedupRemoved` 中仍然有上次的被移除文件 — 这些文件在列表中被红色标记但用户无法 "取消移除"。

### L2-8: mergeConfig.outputName 使用启动时间戳 🟡

```javascript
// merge.js
outputName: nowStamp()  // VBT_20260524_043000
```

每次刷新页面 outputName 自动更新，但用户可能只想微调上一次的名称。没有 "使用上次名称" 的默认行为。

### L2-9: 文件列表滚动性能 🟡

50+ 视频时，FileSourceCard 使用 v-for 无虚拟滚动。每个文件行计算 `fileMetaLine()` (含大小转换、MD5 截断、图标查找) — 这些应该在 computed 中缓存而非每行重新计算。

### L2-10: 多选交互设计 ✅

支持 Shift+Click / Ctrl+Click 多重选择，multi-drag 处理正确。这是好的 UX。

### L2-11: 工具提示有 2s 延迟关闭 ✅

hover tooltip 使用 2 秒关闭 + mouseenter 保持交互，支持打开文件夹/复制路径。这个 pattern 做得很好。

### L2-12: 缩略图预览 — 功能存在但无可见性 🟡

缩略图通过 hover 悬停在图标上触发，但图标极小 (14px 的 ImageOutline)。用户可能永远发现不了这个功能。

### L2-13: 新文件拖入区域提示模糊 🟡

footer 文案 "拖拽排序 · 拖入新文件到此处添加" 同样在 14px 字号下。如果列表有 30 个文件，footer 被卷到视口外，用户无法看到这个提示。

### L2-14: 合并结果卡片缺少操作摘要 🟡

成功时只显示: "合并成功" + 文件名 + 大小 + 分辨率 + fps

应该总结:
```
✅ 合并成功
   去重检测: 通过 ✓ (移除 2 个重复文件)
   分辨率统一: 1080x1920 @ 30fps
   编码器: NVENC h264_nvenc
   CRF: 23 | Preset: medium
   输出: merged_20260524.mp4 (1.2 GB)
```

### L2-15: 从 MergeTab 内部无法直接查看 SubtitleTab 🔴

SubtitleTab 定义了完整流程但无法到达 (见 L1-1)。更重要的问题是 MergeTab 中的 AI 排序调用的是相同的 extract-audio + transcribe-text 端点，但用户在 UI 上看不到这两者的关系。

---

## L3: 辅助功能区 — 5 个发现

### L3-1: SubtitleTab 操作流程完整但独立 🔴 P1 (与 L1-1 合并)

SubtitleTab 是孤岛 — 选择视频 → 提取字幕 → 拿 raw text → LLM 优化/摘要 → 导出。这个流程与 MergeTab 的文件源不共享状态（SubtitleTab 有独立的 `selectedVideo`，MergeTab 有 `merge.files`）。

### L3-2: DataRelationDrawer 功能完整但入口被埋没 🟡

- 6 列表格 (源文件/关联类型/关联文件/MD5/详情)
- 类型筛选 (all/audio/text/subtitle)
- 搜索 (文件名/MD5)
- 缺失文件处理 (弹出更新对话框)
- 进入方式: 顶部 bar 的 ☁️ 云盘 🔗 数据关系 之间的小按钮

在顶部栏仅次于 "云盘" 和 "新媒体" — 用户可能不认为 "数据关系" 是重要功能。

### L3-3: FileRecordsTab 无排序/筛选 🟡 P3

只有清空/刷新按钮。无法按时间排序、按任务类型筛选 (merge/extract/等等)。

### L3-4: CloudDriveTab — 功能空实现 🟡

637 字节的组件，但 WelcomeWizard 中说 "新媒体视频下载 · 功能即将上线"。为不存在的功能保留 UI 会增加用户困惑。

### L3-5: NewMediaModal — 同样空实现

1570 字节的 modal，功能即将上线但已占据顶部栏按钮。

---

## L4: 设置与配置层 — 8 个发现

### L4-1: 六个子抽屉嵌套在设置抽屉中 🟡

SettingsModal 打开后，再打开 WhisperDrawer/FfmpegDrawer 等，形成两层嵌套抽屉。子抽屉从视口右侧滑入，可能与设置抽屉重叠。这些 "子抽屉" 在 template 中实际上通过 v-model:show 绑定，会盖在父抽屉上方。

### L4-2: Whisper 模型下载重复逻辑 ✅→🟡

WelcomeWizard 和 WhisperDrawer 都有独立的模型列表/下载/进度轮询逻辑。如果用户在 Wizard 下载了模型，然后打开 Settings 中 WhisperDrawer，后者需要重新 loadModels()。这不是 bug (API 查询会返回正确状态)，但存在代码重复。

### L4-3: HfTokenCard — 优秀的 UX 设计 ✅

三段式流程 (输入→验证→保存) + 协议检测 + 协议接受指南 + 自动重新验证。验证后提醒保存的 warning alert 是好的 UX 模式。

**唯一改进点:** "验证通过！请点击保存" 的 alert 应该更突出，比如显示为 toast 而不是嵌在抽屉中的 alert。

### L4-4: PortCard — 功能简单但缺少校验 🟡

- 无端口占用检测
- 用户输入 5001，应用重启后 conflict 错误在日志中而非前端反馈
- "应用并重启" 按钮点击后无确认对话框

### L4-5: PyannoteCard — 状态机完整 ✅

状态: not_installed → checking → installing → installed + version + updatable
支持: 安装/更新/卸载/清除缓存/重试 + 进度轮询

### L4-6: GPU 切换 — UI 与后端不一致风险 🟡

SettingsModal 通过 `toggleGpu()` → `cudaSwitch(target)` 切换，然后 `loadGpuSummary()` 重新获取状态。但顶部 bar 的 CUDA toggle 不会自动同步。

### L4-7: 环境检测项 "fix" 操作不平等 🟡

```javascript
async function doFix(item) {
  switch (item.action) {
    case 'install-ffmpeg':  // 自动下载安装
    case 'install-python':  // 自动下载安装
    case 'install-node':    // 自动下载安装
    case 'install-vc-redist':// 自动下载安装
    case 'fix-pip':         // 自动安装
    case 'hf-token-guide':  // 仅打开 URL
    case 'pyannote-guide':  // 仅打开 URL
    case 'vc-redist-url':   // 仅打开 URL
    default:                // '请在设置面板中手动配置'
  }
}
```

部分问题自动解决，部分问题只给链接。用户不知道哪些会 "自动修复" 哪些需要自己动手。无清晰的区分。

### L4-8: 环境检测有 5 分钟缓存 ✅

```javascript
// SettingsModal
const now = Date.now()
if (!app.envCache || (now - app.envCache.timestamp) > 5 * 60 * 1000) {
  loadAllSummaries()
}
```

这是好的设计 — 避免每次打开设置都重新检查。缓存失效后自动刷新。

---

## L5: 任务反馈层 — 6 个发现

### L5-1: TaskProgressBar 的进度值 — 模拟 vs 真实 🔴

```javascript
// FileSourceCard: _startProgress() 使用模拟进度
function _startProgress(label, estimatedSec = 5) {
  let pct = Math.min(85, Math.round(((Date.now() - start) / (estimatedSec * 1000)) * 85))
  // 每秒递增 ~1.7-5.7%, 永远不超过 85%
  // done() 时直接跳到 100%
}

// MergeTab: executeMerge() 使用真实进度
app.pollJob(startResp.job_id, {
  onUpdate: (jr) => { merge.mergeProgress = jr.progress || 0 }
})
```

**问题:** 两种进度系统共存。音频提取/文案转写使用模拟进度（从不准确），合并使用真实进度。用户看到两种不同的进度条体验。

### L5-2: 日志系统的严重性丢失 🟡

```javascript
// 收起的日志预览 — 无颜色
log-preview-item  // all #666 gray

// 展开的日志 — 有颜色
log-info { color: #333 }
log-error { color: #d03050 }
log-warning { color: #f0a500 }
```

收起时无法区分错误/警告日志。3 条预览如果都是 info 级别，用户错过关键错误。

### L5-3: 合并失败 stderr 直接呈现 🟡

```html
<!-- MergeTab: FFmpeg raw stderr -->
<div v-if="merge.mergeStatus !== 'completed' && merge.mergeResult?.stderr">
  {{ merge.mergeResult.stderr }}
</div>
```

用户看到 "Unknown encoder 'libx265'" 而不是 "视频编码器不支持，请切换到 libx264 再试"。

### L5-4: ETA 计算基于模拟进度不可靠 🟡

```javascript
// TaskProgressBar
const estimatedTotal = computed(() => {
  const p = app.processingJob?.progress || 0
  if (p <= 0) return null
  return elapsed.value / (p / 100)
})
```

模拟进度的 ETA 完全不准确。AI 排序的 `estimatedSec * 5` 与实际相差 10-20 倍。

### L5-5: 中止操作两级确认 ✅

先弹出 "确认中止?" + [确认][取消]，防止误触。

### L5-6: 处理完成后缺少"汇总视图" 🟡

合并成功后结果卡片有:
- ✅ 合并完成
- 文件名 / 大小 / 分辨率 / fps / job ID
- [打开文件] [打开位置] [复制地址]

**缺少:**
- 哪些文件被去重移除
- 使用了什么编码参数
- 生成时长
- 中间步骤 (是否提取了音频/转写了字幕)
- "再次执行" / "修改参数重试" 按钮

---

## L6: 状态管理层 — 4 个发现

### L6-1: dedupRemoved 状态归属错误 🟡

```javascript
// app.js — 全局 store
const dedupRemoved = ref(new Set())

// merge.js — 合并 store
// 没有 dedupRemoved
```

去重移除是合并流程内部状态，应该在 merge.js 中。这导致 reset() 时状态不清理 (见 L2-7)。

### L6-2: LLM 配置双写系统复杂度 🟡

```javascript
// WelcomeWizard.onDone()
await window.vbt?.api?.configUpdate?.({ llm: llmCfg })
// also localStorage fallback
app.llmConfig.provider = llmProvider.value
app.llmConfig.apiKey = llmApiKey.value.trim()
await app.persistLlmConfig?.()
```

config 存储在 user_config.json (后端) + localStorage (前端 fallback)。双写增加了同步失败的风险。

### L6-3: 环境检测和模块摘要的缓存键不一致 🟡

```javascript
envCache: null        // { items, timestamp }  — App.js
moduleSummariesCache: {}  // { whisper, ffmpeg, llm, hftoken, pyannote } — App.js
```

两者使用不同的缓存结构和引用方式。

### L6-4: 文件状态持久化 ✅→🟡

`audioResults` 和 `textResults` 在 FileSourceCard 的本地 ref 中 — 刷新后丢失。

---

## 汇总: 新发现问题列表

| 编号 | 层 | 严重性 | 问题 |
|------|----|--------|------|
| **L1-1** | 主窗口 | 🔴 P1 | SubtitleTab 完全不可达 — 无 tab 切换 |
| L1-2 | 主窗口 | 🟡 P2 | CUDA 开关在顶部栏与设置中状态隔离 |
| L1-3 | 主窗口 | 🟡 P2 | 日志栏点击外部立即收起 |
| L1-4 | 主窗口 | 🟡 P3 | 收起时只显示 3 条日志 |
| L1-5 | 主窗口 | ⚠️ P3 | 开发者联系信息全局可见 (隐私) |
| L1-6 | 主窗口 | ⚠️ P3 | 窗口控制工具暴露 |
| L1-7 | 主窗口 | 🟡 P3 | 无响应式断点 |
| **L2-1** | 核心 | 🔴 P1 | 文件添加 → 元信息不自动展示 (确认 P1/P2 链条) |
| **L2-2** | 核心 | 🔴 P1 | 去重开关设计缺陷 (确认 P1/P2 链条) |
| L2-3 | 核心 | 🟡 P2 | 合并前无磁盘/输出大小预检查 |
| L2-4 | 核心 | 🟡 P2 | 音频/文案操作与 AI 排序无关联性提示 |
| L2-5 | 核心 | 🟡 P2 | sortOrder 字符串数组，重命名文件后过期 |
| **L2-6** | 核心 | 🔴 P2.5 | AI 排序无阶段进度，5-10 分钟静默 |
| L2-7 | 核心 | 🟡 P2 | 合并完成后 dedupRemoved 不清理 |
| L2-8 | 核心 | 🟡 P3 | outputName 自动时间戳不记忆 |
| L2-9 | 核心 | 🟡 P3 | 50+ 视频无虚拟滚动性能风险 |
| L2-10 | 核心 | ✅ | 多选交互正确 |
| L2-11 | 核心 | ✅ | 工具提示 2s 延迟关闭 |
| L2-12 | 核心 | 🟡 P3 | 缩略图预览不可发现 |
| L2-13 | 核心 | 🟡 P3 | footer 拖拽提示不可见 |
| L2-14 | 核心 | 🟡 P2 | 合并结果缺少操作摘要 |
| L2-15 | 核心 | 🔴 P1 | 合并面板不显示 Subtitle 关系 |
| L3-1 | 辅助 | 🔴 P1 | SubtitleTab 独立状态不与 MergeTab 共享 |
| L3-2 | 辅助 | 🟡 P3 | DataRelationDrawer 入口被埋没 |
| L3-3 | 辅助 | 🟡 P3 | FileRecordsTab 无排序/筛选 |
| L3-4 | 辅助 | 🟡 P3 | CloudDriveTab 空实现占据 UI |
| L3-5 | 辅助 | 🟡 P3 | NewMediaModal 空实现 |
| L4-1 | 设置 | 🟡 P2 | 6 个子抽屉嵌套在设置中 |
| L4-2 | 设置 | ✅→🟡 P3 | Whisper 下载逻辑在 Wizard + Drawer 重复 |
| L4-3 | 设置 | ✅ | HfTokenCard 三段式 UX 优秀 |
| L4-4 | 设置 | 🟡 P2 | PortCard 无端口占用检测 |
| L4-5 | 设置 | ✅ | PyannoteCard 状态机完整 |
| L4-6 | 设置 | 🟡 P2 | GPU 切换不同步到顶部 bar |
| L4-7 | 设置 | 🟡 P2 | Fix 操作不平等 (自动 vs 手动) |
| L4-8 | 设置 | ✅ | 环境缓存 5 分钟 TTL |
| L5-1 | 反馈 | 🔴 P2 | 两种进度系统 (模拟 vs 真实) 共存 |
| L5-2 | 反馈 | 🟡 P2 | 收起日志无严重性标识 |
| L5-3 | 反馈 | 🟡 P2 | 合并失败 stderr 无翻译 |
| L5-4 | 反馈 | 🟡 P2 | ETA 基于模拟进度不可靠 |
| L5-5 | 反馈 | ✅ | 中止操作两级确认 |
| L5-6 | 反馈 | 🟡 P2 | 合并后无操作摘要 |
| L6-1 | 状态 | 🟡 P2 | dedupRemoved 错放 app.js |
| L6-2 | 状态 | 🟡 P3 | LLM 配置双写复杂度 |
| L6-3 | 状态 | 🟡 P3 | 缓存键不一致 |
| L6-4 | 状态 | 🟡 P2 | 文件状态刷新后丢失 |

---

## 最终统计

| 严重性 | 数量 | 代表问题 |
|--------|------|---------|
| 🔴 P1 | 5 | SubtitleTab 不可达, 元信息不展示, 去重开关, SubtitleTab 孤岛, 无 Tab 切换 |
| 🔴 P2.5 | 1 | AI 排序无阶段进度 |
| 🟡 P2 | 15 | 日志脆弱性, 进度不一致, 无磁盘检查, GPU 状态隔离 |
| 🟡 P3 | 11 | 响应式, 空功能 UI, 缓存一致性 |
| ⚠️ 设计 | 2 | 隐私信息, 开发者工具 |
| ✅ 优秀 | 5 | HfTokenCard, PyannoteCard, 多选, 工具提示, 环境缓存 |

**Phase 3 v1 + v2 合计: 39 个 UX 问题 (v1: 11 + v2: 28)**

**三层截断链条完整确认:**
```
P1: API 截断 (2 字段) → P2: 缓存截断 (3 字段) → P3: 手动加载按钮 (0 自动显示)
P1: API 非自动执行 → P2: 业务逻辑只在合并时 → P3: 开关默认 OFF + 不可发现
P1: AI 排序顺序提取 → P2: 后端无进度推送 → P3: 进度条是模拟的
```

---

## 最优先级: 5 个阻断性问题

| # | 问题 | 当前 | 应有 |
|---|------|------|------|
| 1 | SubtitleTab 不可达 | Tab 切换不存在 | 主界面 Tab 切换或打开单独面板 |
| 2 | 文件元信息隐藏 | 手动点击按钮 → modal | 文件列表中直接显示 |
| 3 | 去重开关无声无息 | 开关底部默认 OFF | 有引导文案的开关，搭配主动检测 |
| 4 | AI 排序进度缺失 | 单行 + 模拟进度条 | 多阶段进度 + 真实后端推送 |
| 5 | 文件状态刷新丢失 | 内存 ref | 持久化到数据库/配置 |