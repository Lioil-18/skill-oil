<!-- 
  WhisperDrawer.vue — Whisper 模型设置抽屉
  功能: 模型列表浏览、下载/切换/删除、推荐模型一键下载、进度轮询
-->
<template>
  <n-drawer v-model:show="localShow" placement="right" :width="720">
    <n-drawer-content title="🎤 Whisper 模型设置">
      <!-- 顶部状态卡片 -->
      <n-alert type="info" :bordered="true" style="margin-bottom:16px">
        <template #header>
          <n-space align="center" :size="16">
            <span v-if="currentModel" style="font-size:15px">当前模型：<strong>{{ currentModel }}</strong></span>
            <span v-else style="color:#999">无模型加载</span>
            <n-divider vertical />
            <span style="color:#999;font-size:13px">已下载 {{ downloadedCount }} / {{ models.length }} 个</span>
            <n-tag :type="deviceTagType" size="small">{{ deviceLabel }}</n-tag>
          </n-space>
        </template>
      </n-alert>

      <!-- 推荐下载区（turbo 为默认推荐） -->
      <n-card size="small" style="margin-bottom:16px" v-if="recommendedModel && !recommendedModel.is_downloaded">
        <n-space vertical :size="8">
          <n-space align="center" justify="space-between">
            <n-space align="center" :size="8">
              <span style="font-size:14px">🎯 推荐模型</span>
              <n-tag type="warning" size="small">{{ recommendedModel.label || recommendedModel.name }}</n-tag>
              <span style="font-size:12px;color:#999">{{ formatSize(recommendedModel.size_mb) }}</span>
            </n-space>
            <n-space :size="6">
              <n-progress
                v-if="downloadingId === recommendedModel.name"
                type="line"
                :percentage="downloadProgress"
                :height="4"
                style="width:80px"
              />
              <n-button
                size="small" type="primary" secondary
                :loading="downloadingId === recommendedModel.name"
                @click="onDownload(recommendedModel.name)"
              >一键下载推荐模型</n-button>
            </n-space>
          </n-space>
          <span style="font-size:12px;color:#888">{{ modelDetailDescriptions[recommendedModel.name] || '' }}</span>
        </n-space>
      </n-card>

      <!-- 模型列表 -->
      <n-card size="small" title="全部模型">
        <div v-for="m in sortedModels" :key="m.name" class="model-row">
          <div class="model-info-col">
            <n-space align="center" :size="10">
              <span class="model-name">{{ m.label || m.name }}</span>
              <span class="model-meta">{{ formatSize(m.size_mb) }} · VRAM ≈{{ m.vram_gb }}GB</span>
              <n-tag v-if="m.is_builtin" type="warning" size="tiny">内置</n-tag>
              <n-tag v-if="m.is_current" type="success" size="tiny">当前使用</n-tag>
              <n-tag v-else-if="m.is_downloaded" type="info" size="tiny">已下载</n-tag>
              <n-tag v-else type="default" size="tiny">未下载</n-tag>
            </n-space>
            <span class="model-desc">{{ modelDetailDescriptions[m.name] || m.description || '' }}</span>
          </div>
          <n-space :size="6" class="model-actions">
            <n-progress
              v-if="downloadingId === m.name"
              type="line"
              :percentage="downloadProgress"
              :height="4"
              style="width:80px"
            />
            <n-button
              v-if="!m.is_downloaded"
              size="tiny" type="primary"
              :loading="downloadingId === m.name"
              @click="onDownload(m.name)"
            >下载</n-button>
            <n-button
              v-if="m.is_downloaded && !m.is_current"
              size="tiny" secondary
              @click="onSwitch(m.name)"
            >切换</n-button>
            <n-button
              v-if="m.is_downloaded && !m.is_current"
              size="tiny" type="error" secondary
              @click="onDelete(m.name)"
              :loading="deletingId === m.name"
            >删除</n-button>
          </n-space>
        </div>
        <n-empty v-if="models.length === 0" description="暂无模型数据" style="padding:20px" />
      </n-card>

      <!-- 路径信息 -->
      <n-card size="small" style="margin-top:12px" title="存储路径">
        <span style="font-size:12px;color:#666;word-break:break-all">{{ modelPath }}</span>
      </n-card>

      <template #footer>
        <n-button @click="localShow = false">关闭</n-button>
      </template>
    </n-drawer-content>
  </n-drawer>
</template>

<script setup>
import { ref, computed, watch, onBeforeUnmount } from 'vue'
import {
  NDrawer, NDrawerContent, NCard, NSpace, NTag, NButton,
  NProgress, NDivider, NAlert, NEmpty, useMessage,
} from 'naive-ui'

const props = defineProps({ show: Boolean })
const emit = defineEmits(['update:show', 'updated'])
const message = useMessage()

const localShow = computed({
  get: () => props.show,
  set: (v) => emit('update:show', v),
})

const models = ref([])
const currentModel = ref('')
const downloadingId = ref(null)
const downloadProgress = ref(0)
const deletingId = ref(null)
let pollTimer = null

// 前端模型详细描述（后端仅返回简短描述，前端补充中文说明）
const modelDetailDescriptions = {
  tiny: '体积最小、速度最快、占用极低，中文识别准确率最低',
  base: '比 Tiny 稍好，速度依然极快，基础中文识别够用',
  small: '速度与准确率均衡，日常短视频最常用，中文表现大幅提升',
  medium: '中文识别优秀，支持长视频、嘈杂环境、多人对话，准确率高',
  turbo: '默认选项，长视频批量处理、大文件、高清精准字幕，兼顾速度与质量',
  'large-v3': '目前准确率天花板，支持多语言、方言、嘈杂音、专业术语、超长音频',
}

const modelPath = ref('~/.cache/whisper')

async function loadCachePath() {
  try {
    const p = await window.vbt?.api?.whisperCachePath?.()
    if (p) modelPath.value = p
  } catch { /* keep fallback */ }
}

const downloadedCount = computed(() => models.value.filter(m => m.is_downloaded).length)
const recommendedModel = computed(() => models.value.find(m => m.name === 'turbo') || models.value.find(m => m.name === 'medium'))

// 排序：小→大，按用户指定顺序
const modelOrder = ['tiny', 'base', 'small', 'medium', 'turbo', 'large-v3']
const sortedModels = computed(() => {
  return [...models.value].sort((a, b) => {
    const ia = modelOrder.indexOf(a.name), ib = modelOrder.indexOf(b.name)
    if (ia >= 0 && ib >= 0) return ia - ib
    if (ia >= 0) return -1
    if (ib >= 0) return 1
    return a.name.localeCompare(b.name)
  })
})

const deviceLabel = computed(() => 'CPU')
const deviceTagType = computed(() => 'default')

async function load() {
  try {
    const r = await window.vbt?.api.whisperModels()
    if (r?.ok) {
      models.value = r.models || []
      currentModel.value = r.current || ''
    }
  } catch (e) {
    message.error('Whisper 模型列表加载失败: ' + (e.message || '未知错误'))
  }
}

async function onDownload(name) {
  downloadingId.value = name
  downloadProgress.value = 0
  try {
    await window.vbt?.api.whisperDownload(name)
    startProgressPoll(name)
  } catch (e) {
    message.error(`下载 ${name} 失败: ${e.message || ''}`)
    downloadingId.value = null
  }
}

function startProgressPoll(expectedModel) {
  stopPoll()
  pollTimer = setInterval(async () => {
    try {
      const r = await window.vbt?.api.whisperProgress()
      if (!r) { stopPoll(); downloadingId.value = null; return }
      if (r.active && r.model === expectedModel) {
        downloadProgress.value = Math.round(r.progress || 0)
      } else if (r.stage === 'idle' || !r.active) {
        downloadProgress.value = 100
        stopPoll()
        downloadingId.value = null
        // Retry load() until backend confirms model is downloaded
        let downloaded = false
        for (let retry = 0; retry < 8; retry++) {
          await load()
          if (models.value.find(m => m.name === expectedModel)?.is_downloaded) {
            downloaded = true
            break
          }
          if (retry < 7) await new Promise(r => setTimeout(r, 600))
        }
        emit('updated')
        if (downloaded) {
          message.success(`${expectedModel} 下载完成`)
        } else {
          message.warning(`${expectedModel} 下载完成，请手动刷新页面`)
        }
      }
    } catch {
      stopPoll()
      downloadingId.value = null
    }
  }, 1500)
}

function stopPoll() {
  if (pollTimer) { clearInterval(pollTimer); pollTimer = null }
}

async function onSwitch(name) {
  try {
    const r = await window.vbt?.api.whisperSwitch(name)
    if (r?.ok) { await load(); emit('updated'); message.success(`已切换至 ${name}`) }
    else { message.error('切换失败') }
  } catch (e) { message.error('切换失败: ' + (e.message || '')) }
}

async function onDelete(name) {
  // U-1: Confirmation dialog
  if (!confirm(`确定要删除 Whisper 模型 "${name}" 吗？\n\n删除后需要重新下载才能使用。`)) return
  deletingId.value = name
  try {
    const r = await window.vbt?.api.whisperDelete(name)
    if (r?.ok) { await load(); emit('updated'); message.success(`已删除 ${name}`) }
    else { message.error('删除失败') }
  } catch (e) { message.error('删除失败: ' + (e.message || '')) }
  finally { deletingId.value = null }
}

function formatSize(mb) {
  if (!mb && mb !== 0) return ''
  return +mb >= 1000 ? `${(+mb / 1000).toFixed(1)} GB` : `${+mb} MB`
}

watch(() => props.show, (v) => {
  if (v) { load(); loadCachePath(); stopPoll() } else { stopPoll() }
})
onBeforeUnmount(stopPoll)
</script>

<style scoped>
.model-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 4px;
  border-bottom: 1px solid #f0f0f0;
  gap: 12px;
}
.model-row:last-child { border-bottom: none }
.model-info-col {
  display: flex;
  flex-direction: column;
  gap: 3px;
  flex: 1;
  min-width: 0;
}
.model-name { font-size: 13px; font-weight: 600; color: #333 }
.model-meta { font-size: 11px; color: #999 }
.model-desc { font-size: 11px; color: #888; line-height: 1.4 }
.model-actions { flex-shrink: 0 }
</style>