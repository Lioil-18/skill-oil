<template>
  <div class="subtitle-tab">
    <n-card title="📝 字幕提取" size="small" class="section-card">
      <n-space align="center">
        <n-button @click="onSelectAndExtract" :loading="extracting" :disabled="extracting">
          <template #icon><n-icon><videocam-outline /></n-icon></template>
          选择视频并提取字幕
        </n-button>
        <span v-if="selectedVideo" class="selected-video">{{ selectedVideo }}</span>
        <span v-else class="no-video">请选择一个视频文件</span>
      </n-space>
    </n-card>

    <n-card v-if="showResult" title="📊 文案处理" size="small" class="section-card">
      <template #header-extra>
        <n-space>
          <n-select v-model:value="optimizeStyle" :options="styleOptions" size="tiny" style="width:120px" placeholder="优化风格" />
          <n-button size="tiny" secondary @click="onSummarize" :disabled="doSummarize || !rawText">📄 摘要</n-button>
          <n-button size="tiny" type="primary" @click="onOptimize" :loading="optimizing" :disabled="optimizing || !rawText">
            ✨ 优化文案
          </n-button>
        </n-space>
      </template>
      <n-space justify="end" style="margin-bottom:8px">
        <n-button-group>
          <n-button size="tiny" :type="viewMode==='plain'?'primary':'default'" @click="viewMode='plain'">纯文本</n-button>
          <n-button size="tiny" :type="viewMode==='json'?'primary':'default'" @click="viewMode='json'">JSON</n-button>
          <n-button size="tiny" :type="viewMode==='markdown'?'primary':'default'" @click="viewMode='markdown'">Markdown</n-button>
        </n-button-group>
        <n-button size="tiny" secondary @click="onExport">
          <template #icon><n-icon><download-outline /></n-icon></template>
          导出
        </n-button>
      </n-space>
      <text-diff :left-title="'原始字幕'" :right-title="'LLM 优化文案'" :left-content="rawText" :right-content="optimizedText" :mode="viewMode" />
    </n-card>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { NCard, NButton, NIcon, NSpace, NButtonGroup, NSelect, useMessage } from 'naive-ui'
import { VideocamOutline, DownloadOutline } from '@vicons/ionicons5'
import { useAppStore } from '../stores/app.js'
import TextDiff from './TextDiff.vue'

const app = useAppStore()
const message = useMessage()
const extracting = ref(false)
const optimizing = ref(false)
const selectedVideo = ref('')
const showResult = ref(false)
const viewMode = ref('plain')
const rawText = ref('')
const optimizedText = ref('')
const optimizeStyle = ref('polish')
const srtPath = ref('')

const styleOptions = [
  { label: '润色',        value: 'polish' },
  { label: '摘要',        value: 'summary' },
  { label: '社交媒体',    value: 'social' },
  { label: '短视频',      value: 'short_video' },
  { label: '小红书',      value: 'xiaohongshu' },
  { label: '微博',        value: 'weibo' },
  { label: '公众号',      value: 'wechat' },
]

/** Extract the last JSON object from mixed stdout (info lines + JSON). */
function parseLastJson(stdout) {
  if (!stdout) return null
  // Remove leading non-JSON lines, find the last { ... } block
  const m = stdout.match(/\{(?:[^{}]|(?:\{[^{}]*\}))*\}/g)
  if (!m) return null
  const last = m[m.length - 1]
  try { return JSON.parse(last) } catch { return null }
}

function segmentsToText(parsed) {
  if (!parsed?.segments) return ''
  return parsed.segments.map(s => s.optimized || s.text || '').join('\n')
}

async function onSelectAndExtract() {
  const vbt = window.vbt
  if (!vbt?.dialog) { message.warning('仅 Electron 环境支持'); return }

  const res = await vbt.dialog.selectVideoFiles()
  if (res.canceled || !res.files?.length) return

  const videoPath = res.files[0]
  const name = videoPath.split(/[\\/]/).pop()
  selectedVideo.value = name
  extracting.value = true
  app.addLog(`字幕提取: ${name}`)

  try {
    // diarize=false — speaker diarization requires pyannote (heavy), off by default
    const r = await vbt.api.extractSubtitles(videoPath, false)
    if (!r?.ok) {
      message.error(`提取失败: ${r?.stderr || '未知错误'}`)
      app.addLog(`字幕提取失败: ${r?.stderr || ''}`, 'error')
      return
    }
    rawText.value = r.transcript || ''
    srtPath.value = r.srt_path || ''
    optimizedText.value = ''
    showResult.value = true
    app.addLog(`字幕提取完成, ${rawText.value.length} 字符`)
    message.success('字幕提取完成')
  } catch (e) {
    message.error(`提取异常: ${e.message}`)
    app.addLog(`提取异常: ${e.message}`, 'error')
  } finally {
    extracting.value = false
  }
}

async function onOptimize() {
  const cfg = app.llmConfig
  if (!cfg?.apiKey) { message.warning('请先在设置中配置 LLM API Key'); return }
  if (!rawText.value) { message.warning('请先提取字幕'); return }

  optimizing.value = true
  app.addLog(`LLM 优化中 (${optimizeStyle.value})...`)
  try {
    const plainCfg = JSON.parse(JSON.stringify(cfg))
    const r = await window.vbt?.api.llmOptimize(rawText.value, optimizeStyle.value, plainCfg)
    if (!r?.ok) {
      message.error(`优化失败: ${r?.stderr || '未知错误'}`)
      app.addLog(`LLM 优化失败: ${r?.stderr || ''}`, 'error')
      return
    }
    const parsed = parseLastJson(r.stdout)
    optimizedText.value = segmentsToText(parsed) || r.stdout || ''
    const charCount = optimizedText.value.length
    app.addLog(`LLM 优化完成 (${optimizeStyle.value}), ${charCount} 字符`)
    message.success(`文案优化完成, ${charCount} 字符`)
  } catch (e) {
    message.error(`优化异常: ${e.message}`)
    app.addLog(`优化异常: ${e.message}`, 'error')
  } finally {
    optimizing.value = false
  }
}

async function onSummarize() {
  const cfg = app.llmConfig
  if (!cfg?.apiKey) { message.warning('请先在设置中配置 LLM API Key'); return }
  if (!rawText.value) return

  optimizing.value = true
  app.addLog('LLM 摘要中...')
  try {
    const plainCfg = JSON.parse(JSON.stringify(cfg))
    const r = await window.vbt?.api.llmSummarize(rawText.value, '', plainCfg)
    if (!r?.ok) {
      message.error(`摘要失败: ${r?.stderr || '未知错误'}`)
      app.addLog(`摘要失败: ${r?.stderr || ''}`, 'error')
      return
    }
    const parsed = parseLastJson(r.stdout)
    optimizedText.value = (parsed?.summary || r.stdout || '').trim()
    app.addLog(`摘要完成, ${optimizedText.value.length} 字符`)
    message.success('摘要完成')
  } catch (e) {
    message.error(`摘要异常: ${e.message}`)
    app.addLog(`摘要异常: ${e.message}`, 'error')
  } finally {
    optimizing.value = false
  }
}

function onExport() {
  if (!rawText.value && !optimizedText.value) { message.warning('没有可导出内容'); return }
  const src = srtPath.value || 'VBT_Output 目录'
  message.success(`SRT 已保存: ${src}`)
  app.addLog('导出文案')
}
</script>

<style lang="scss" scoped>
.subtitle-tab { display: flex; flex-direction: column; gap: 12px; max-width: 900px; margin: 0 auto; }
.section-card { border-radius: 10px; }
.selected-video { font-size: 13px; color: #18a058; font-weight: 500; }
.no-video { font-size: 13px; color: #999; font-style: italic; }
</style>