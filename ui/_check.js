/* template */
        刷新
      </n-button>
    </n-space>

    <n-data-table
      v-if="records.length > 0"
      :columns="columns" :data="records" :bordered="false"
      size="small" :row-props="rowProps" max-height="460"
    />

    <n-empty v-if="records.length===0 && !loading" description="暂无处理记录" style="padding:32px" />
  </div>
</template>


import { ref, h, onMounted } from 'vue'
import { NDataTable, NButton, NIcon, NSpace, NEmpty, NPopover, NTag, useMessage } from 'naive-ui'
import { RefreshOutline, VideocamOutline, MusicalNotesOutline, DocumentTextOutline, FolderOpenOutline, CopyOutline } from '@vicons/ionicons5'

const message = useMessage()
const loading = ref(false)
const records = ref([])

onMounted(() => { onRefresh() })

// ----- helpers -----
function fmtTime(iso) {
  if (!iso) return ''
  const d = new Date(iso)
  const pad = n => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

function fmtSize(bytes) {
  if (!bytes || bytes <= 0) return ''
  return bytes < 1048576 ? (bytes / 1024).toFixed(1) + ' KB'
    : (bytes / 1048576).toFixed(1) + ' MB'
}

function outputIcon(type) {
  if (type === 'video') return h(VideocamOutline)
  if (type === 'audio') return h(MusicalNotesOutline)
  return h(DocumentTextOutline)
}

function copyToClipboard(text) {
  navigator.clipboard?.writeText(text).then(
    () => message.success('已复制到剪贴板'),
    () => message.error('复制失败')
  )
}

// ----- columns -----
const columns = [
  {
    title: 'MD5', key: 'md5', width: 100,
    render(row) {
      const srcs = row.sources || []
      if (srcs.length === 0) return h('span', { style: 'color:#999;font-size:12px' }, '—')
      const md5s = [...new Set(srcs.filter(s => s.md5).map(s => s.md5))]
      if (md5s.length === 0) return h('span', { style: 'color:#999;font-size:12px' }, '—')
      const first = md5s[0].slice(0, 8)
      if (md5s.length === 1) {
        return h(NPopover, { trigger:'hover', style:'max-width:420px' }, {
          trigger: () => h('code', { style:'font-size:11px;color:#18a058;cursor:default' }, first),
          default: () => h('div', null, [
            h('div', { style:'font-size:12px;font-weight:600;margin-bottom:4px' }, 'MD5'),
            h('code', { style:'font-size:11px;word-break:break-all' }, md5s[0]),
            h(NButton, { size:'tiny', text:true, style:'margin-top:4px', onClick:() => copyToClipboard(md5s[0]) },
              { default: () => '复制' }),
          ]),
        })
      }
      return h(NPopover, { trigger:'hover', style:'max-width:420px' }, {
        trigger: () => h('code', { style:'font-size:11px;color:#f0a500;cursor:default' }, first + '…'),
        default: () => h('div', { style:'max-height:200px;overflow:auto' }, md5s.map((m,i) =>
          h('div', { key:i, style:'margin-bottom:4px' }, [
            h('code', { style:'font-size:11px;word-break:break-all' }, m),
            h(NButton, { size:'tiny', text:true, style:'margin-left:8px', onClick:() => copyToClipboard(m) },
              { default: () => '复制' }),
          ])
        )),
      })
    },
  },

  {
    title: '产出', key: 'outputs', width: 180,
    render(row) {
      const outs = row.outputs || []
      const srcs = row.sources || []
      if (outs.length === 0) return h('span', { style: 'color:#999;font-size:12px' }, '—')

      // Build source info popover content
      const srcPopover = srcs.length > 0
        ? h('div', { style: 'max-height:200px;overflow:auto;min-width:200px' }, [
            h('div', { style: 'font-size:12px;font-weight:600;margin-bottom:4px;color:#8892b0' }, '来源文件'),
            ...srcs.map((s, i) => h('div', { key: i, style: 'font-size:11px;color:#ccd6f6;padding:2px 0;border-bottom:1px solid #333' }, [
              h('span', { style: 'margin-right:6px' }, ['mp4','avi','mov','mkv','webm'].includes((s.name||'').split('.').pop()?.toLowerCase()) ? '🎬' : '📄'),
              h('span', null, s.name),
            ])),
          ])
        : null

      return h('div', { style: 'display:flex;flex-direction:column;gap:4px' }, outs.map((o, i) =>
        srcPopover && srcs.length > 0
          ? h(NPopover, { key: i, trigger: 'hover', placement: 'right', style: 'max-width:360px' }, {
              trigger: () => h('div', { style: 'display:flex;align-items:center;gap:4px;font-size:12px' }, [
                h(NIcon, { size: 14, style: { color: o.type==='video'?'#4ecdc4':o.type==='audio'?'#f0a500':'#18a058' } },
                  { default: () => outputIcon(o.type) }),
                h('span', {
                  style: `flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;${o.exists?'color:#ccd6f6':'color:#888;text-decoration:line-through'}`
                }, o.name),
                o.exists && o.size_mb ? h('span', { style: 'color:#8892b0;flex-shrink:0' }, o.size_mb + ' MB')
                  : o.exists ? null
                  : h('span', { style: 'color:#ff6b6b;font-size:11px;flex-shrink:0' }, '已删除'),
              ]),
              default: () => srcPopover,
            })
          : h('div', { key: i, style: 'display:flex;align-items:center;gap:4px;font-size:12px' }, [
              h(NIcon, { size: 14, style: { color: o.type==='video'?'#4ecdc4':o.type==='audio'?'#f0a500':'#18a058' } },
                { default: () => outputIcon(o.type) }),
              h('span', {
                style: `flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;${o.exists?'color:#ccd6f6':'color:#888;text-decoration:line-through'}`
              }, o.name),
              o.exists && o.size_mb ? h('span', { style: 'color:#8892b0;flex-shrink:0' }, o.size_mb + ' MB')
                : o.exists ? null
                : h('span', { style: 'color:#ff6b6b;font-size:11px;flex-shrink:0' }, '已删除'),
            ])
      ))
    },
  },
  { title: '类型', key: 'task_type', width: 70,
    render(row) {
      return h(NTag, { size:'small', type: row.task_type==='merge'?'info':'warning', bordered:false },
        { default: () => row.task_type==='merge'?'合并':'字幕' })
    },
  },
  { title: '描述', key: 'description', ellipsis: { tooltip: true }, minWidth: 140 },
  { title: '日期', key: 'created', width: 130, sorter: true,
    render(row) { return fmtTime(row.created) },
  },
  {
    title: '状态', key: 'status', width: 60,
    render(row) {
      const allOk = row.all_exist !== false
      return h(NTag, { size:'small', type: allOk?'success':'warning', bordered:false },
        { default: () => allOk?'完成':'部分缺失' })
    },
  },
]

function rowProps(row) {
  // Click row → find first existing output and open its folder
  return {
    style: 'cursor:pointer',
    onClick: () => {
      const out = (row.outputs || []).find(o => o.exists && o.path)
      if (out) {
        window.vbt?.shell.showItemInFolder(out.path)
      } else {
        message.info('没有可定位的产出文件')
      }
    },
  }
}

async function onRefresh() {
  loading.value = true
  try {
    const r = await window.vbt?.api.refreshRecords()
    if (r?.ok) {
      records.value = r.records || []
    } else {
      const r2 = await window.vbt?.api.getRecords()
      records.value = r2?.records || []
    }
  } catch (e) {
    message.error(`刷新失败: ${e.message}`)
  } finally {
    loading.value = false
  }
}


/* style */
//---
/* template */
          新媒体视频下载 · 功能即将上线
        </n-tooltip>
        <n-button size="tiny" quaternary @click="showCloudModal = true">☁️ 云盘</n-button>
        <n-button size="tiny" quaternary @click="showRecordsModal = true">📋 记录</n-button>
        <n-button size="tiny" quaternary @click="app.showSettings = true">⚙️ 设置</n-button>
      </div>
      <GlobalProgressBar v-if="app.processingJob" />
      <!-- 顶部常驻日志栏 -->
      <div class="log-bar">
        <div class="log-bar-title">📋 日志</div>
        <div class="log-bar-entries" ref="logBarRef">
          <span v-for="(entry, i) in app.logs" :key="i" :class="['log-bar-entry', 'log-' + entry.type]">
            <span class="log-bar-date">{{ entry.dateStr || '' }}</span>
            <span class="log-bar-msg">{{ entry.msg }}</span>
          </span>
        </div>
        <n-button size="tiny" text @click="app.clearLogs()" style="flex-shrink:0">清空</n-button>
      </div>
      <div class="content">
        <MergeTab />
      </div>

      <!-- 云盘弹窗 -->
      <n-modal v-model:show="showCloudModal" preset="card" title="☁️" style="width:700px;max-width:90vw" :mask-closable="false">
        <CloudDriveTab />
      </n-modal>

      <!-- 记录弹窗 -->
      <n-modal v-model:show="showRecordsModal" preset="card" title="📋 处理记录" style="width:700px;max-width:90vw" :mask-closable="false">
        <FileRecordsTab />
      </n-modal>

      <NewMediaModal v-model:show="showNewMedia" />
      <SettingsModal
        v-if="app.showSettings"
        @close="app.showSettings = false"
      />

      <!-- 右下角窗口控制图标 -->
      <div class="win-controls">
        <n-tooltip trigger="hover" placement="left">
          <template #trigger>
            <n-button size="tiny" quaternary @click="newWindow">
              <template #icon><n-icon :size="16"><DuplicateOutline /></n-icon></template>
            </n-button>
          </template>
          新建窗口
        </n-tooltip>
        <n-tooltip trigger="hover" placement="left">
          <template #trigger>
            <n-button size="tiny" quaternary @click="reloadPage">
              <template #icon><n-icon :size="16"><RefreshOutline /></n-icon></template>
            </n-button>
          </template>
          刷新页面
        </n-tooltip>
        <n-tooltip trigger="hover" placement="left">
          <template #trigger>
            <n-button size="tiny" quaternary @click="forceReloadPage">
              <template #icon><n-icon :size="16"><RefreshCircleOutline /></n-icon></template>
            </n-button>
          </template>
          强制刷新页面
        </n-tooltip>
      </div>
    </n-message-provider>
  </div>
</template>


import { ref, onMounted, nextTick, watch } from 'vue'
import { NButton, NModal, NMessageProvider, NSwitch, NTooltip, NIcon } from 'naive-ui'
import { DuplicateOutline, RefreshOutline, RefreshCircleOutline } from '@vicons/ionicons5'
import { useAppStore } from './stores/app.js'
import MergeTab from './components/MergeTab.vue'
import CloudDriveTab from './components/CloudDriveTab.vue'
import FileRecordsTab from './components/FileRecordsTab.vue'
import GlobalProgressBar from './components/GlobalProgressBar.vue'
import SettingsModal from './components/SettingsModal.vue'
import NewMediaModal from './components/NewMediaModal.vue'

const app = useAppStore()
const showCloudModal = ref(false)
const showRecordsModal = ref(false)
const showNewMedia = ref(false)
const cudaAvailable = ref(false)
const cudaEnabled = ref(false)
const cudaChecking = ref(false)

async function checkCuda() {
  cudaChecking.value = true
  try {
    const r = await window.vbt?.api.cudaStatus()
    if (r?.ok) cudaAvailable.value = !!r.cuda_available
  } catch { cudaAvailable.value = false }
  cudaChecking.value = false
}

async function toggleCuda(v) {
  cudaEnabled.value = v
  try { await window.vbt?.api.cudaSwitch(v ? 'cuda' : 'cpu') }
  catch { app.addLog('CUDA 切换失败', 'error'); cudaEnabled.value = !v }
}

onMounted(() => { checkCuda() })

const logBarRef = ref(null)
watch(() => app.logs.length, () => {
  nextTick(() => {
    if (logBarRef.value) logBarRef.value.scrollLeft = logBarRef.value.scrollWidth
  })
})

async function newWindow() { try { await window.vbt?.window?.newWindow() } catch {} }
async function reloadPage() { try { await window.vbt?.window?.reload() } catch {} }
async function forceReloadPage() { try { await window.vbt?.window?.forceReload() } catch {} }


/* style */
//---
import { defineStore } from 'pinia'
import { ref, computed } from 'vue'

const STORAGE_KEY = 'vbt_llm_config'
const LOG_KEY = 'vbt_logs'
const MAX_LOGS = 500

function _fmtLogTime(ts) {
  const d = new Date(ts)
  const pad = n => String(n).padStart(2,'0')
  return `${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
}

function _loadLogs() {
  try {
    const raw = localStorage.getItem(LOG_KEY)
    return raw ? JSON.parse(raw) : []
  } catch { return [] }
}

export const useAppStore = defineStore('app', () => {
  const tabs = [
    { id: 'merge',    label: '视频合并' },
    { id: 'subtitle', label: '字幕处理' },
  ]
  const activeTab = ref('merge')

  const showSettings = ref(false)

  const llmConfig = ref({
    provider: 'deepseek', model: 'deepseek-chat',
    apiBase: 'https://api.deepseek.com/v1', apiKey: '',
  })
  const llmEnabled = ref(true)
  const promptTemplate = ref('')

  const whisperModels = ref([])
  const currentWhisperModel = ref('turbo')
  const whisperDownloading = ref(null)

  const processingJob = ref(null)
  const showLog = ref(true)
  const logs = ref(_loadLogs())
  const dedupRemoved = ref(new Set())

  const providers = [
    { id: 'openai',   name: 'OpenAI',     apiBase: 'https://api.openai.com/v1', models: ['gpt-4.1','gpt-4o','gpt-4o-mini','o4-mini','o3-mini'] },
    { id: 'deepseek', name: 'DeepSeek',    apiBase: 'https://api.deepseek.com/v1', models: ['deepseek-v4-pro','deepseek-v4-flash','deepseek-chat','deepseek-reasoner'] },
    { id: 'qwen',     name: '通义千问',    apiBase: 'https://dashscope.aliyuncs.com/compatible-mode/v1', models: ['qwen3-max','qwen-plus','qwen-max','qwen-turbo'] },
    { id: 'ernie',    name: '百度文心',    apiBase: 'https://aip.baidubce.com/rpc/2.0/ai_custom/v1/wenxinworkshop/chat', models: ['ernie-4.5','ernie-4.0-turbo','ernie-3.5'] },
    { id: 'ollama',   name: 'Ollama (本地)', apiBase: 'http://localhost:11434/v1', models: ['llama3','qwen2.5','mistral','deepseek-r1'] },
    { id: 'vllm',     name: 'vLLM (本地)',  apiBase: 'http://localhost:8000/v1', models: [] },
    { id: 'custom',   name: '自定义',       apiBase: '', models: [] },
  ]

  const selectedProvider = computed(() => providers.find(p => p.id === llmConfig.value.provider))

  function setLlmProvider(id) {
    const p = providers.find(x => x.id === id)
    if (!p) return
    llmConfig.value.provider = id
    llmConfig.value.apiBase = p.apiBase
    if (p.models.length > 0) llmConfig.value.model = p.models[0]
    else llmConfig.value.model = ''
  }

  // --- localStorage persistence ---
  function loadPersistedConfig() {
    try {
      const saved = localStorage.getItem(STORAGE_KEY)
      if (!saved) return
      const cfg = JSON.parse(saved)
      if (cfg.provider) llmConfig.value.provider = cfg.provider
      if (cfg.model) llmConfig.value.model = cfg.model
      if (cfg.apiBase) llmConfig.value.apiBase = cfg.apiBase
      if (cfg.apiKey) llmConfig.value.apiKey = cfg.apiKey
      if (cfg.llmEnabled !== undefined) llmEnabled.value = cfg.llmEnabled
    } catch { /* ignore corrupt data */ }
  }

  function persistLlmConfig() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify({
        provider: llmConfig.value.provider,
        model: llmConfig.value.model,
        apiBase: llmConfig.value.apiBase,
        apiKey: llmConfig.value.apiKey,
        llmEnabled: llmEnabled.value,
      }))
    } catch { /* quota exceeded, ignore */ }
  }

  function clearLlmConfig() {
    llmConfig.value.apiKey = ''
    try { localStorage.removeItem(STORAGE_KEY) } catch {}
  }

  loadPersistedConfig()

  function addLog(msg, type = 'info') {
    const entry = { time: Date.now(), dateStr: _fmtLogTime(Date.now()), msg, type }
    logs.value.push(entry)
    if (logs.value.length > MAX_LOGS) logs.value.shift()
    try { localStorage.setItem(LOG_KEY, JSON.stringify(logs.value.slice(-200))) } catch {}
  }

  function clearLogs() {
    logs.value = []
    try { localStorage.removeItem(LOG_KEY) } catch {}
  }

  return {
    tabs, activeTab, showSettings,
    llmConfig, llmEnabled, promptTemplate,
    whisperModels, currentWhisperModel, whisperDownloading,
    processingJob, showLog, logs, dedupRemoved,
    providers, selectedProvider,
    setLlmProvider, persistLlmConfig, clearLlmConfig,
    addLog, clearLogs,
  }
})
//---
/* template */
                默认执行H.264，视频编码libx264，音频编码aac；CRF参考：0=无损 | 18=视觉无损 | 23=默认 | 28=良好 | 35+=极小体积
              </n-tooltip>
            </template>
            <n-slider v-model:value="merge.mergeConfig.crf" :min="0" :max="51" :step="1" :marks="{ 0:'0', 18:'', 23:'', 28:'', 35:'', 51:'51' }" />
          </n-form-item>
        </n-grid-item>
        <n-grid-item>
          <n-form-item label="编码预设" label-placement="left" :show-feedback="false">
            <n-select v-model:value="merge.mergeConfig.preset" :options="presetOptions" size="small" />
          </n-form-item>
        </n-grid-item>
        <n-grid-item>
          <n-form-item label="输出名称" label-placement="left" :show-feedback="false">
            <n-input v-model:value="merge.mergeConfig.outputName" size="small" placeholder="merged_output" />
          </n-form-item>
        </n-grid-item>
        <n-grid-item>
          <n-button type="primary" block @click="startMerge" :loading="merge.mergeStatus === 'running'" :disabled="merge.files.length < 2 || merge.mergeStatus === 'running'">▶ 开始合并</n-button>
        </n-grid-item>
        <n-grid-item>
          <div class="switch-row">
            <n-switch v-model:value="unifyResolution" size="small" />
            <span class="switch-label">分辨率/帧率统一</span>
          </div>
        </n-grid-item>
        <n-grid-item>
          <div class="switch-row">
            <n-switch v-model:value="dedupCheck" size="small" />
            <span class="switch-label">去重核验</span>
          </div>
        </n-grid-item>
      </n-grid>
    </n-card>

    <n-card v-if="merge.mergeResult" title="📊 结果" size="small" class="section-card result-card">
      <div class="result-row">
        <div class="result-status">
          <n-icon :size="20" :color="merge.mergeStatus === 'completed' ? '#18a058' : '#d03050'">
            <checkmark-circle-outline v-if="merge.mergeStatus === 'completed'" />
            <close-circle-outline v-else />
          </n-icon>
          <span :class="['result-label', merge.mergeStatus === 'completed' ? 'success' : 'error']">
            {{ merge.mergeStatus === 'completed' ? '合并成功' : '合并失败' }}
          </span>
        </div>
        <div class="result-actions">
          <n-button v-if="merge.mergeStatus === 'completed' && merge.mergeResult?.output_path" size="small" type="primary" @click="openFile">
            <template #icon><n-icon><play-outline /></n-icon></template>
            打开文件
          </n-button>
          <n-button v-if="merge.mergeStatus === 'completed'" size="small" secondary @click="openOutput">
            <template #icon><n-icon><folder-open-outline /></n-icon></template>
            打开位置
          </n-button>
          <n-button v-if="merge.mergeStatus === 'completed' && merge.mergeResult?.output_path" size="small" text @click="copyPath">
            <template #icon><n-icon><copy-outline /></n-icon></template>
            复制地址
          </n-button>
          <n-tag v-if="merge.jobId" type="info" size="small">Job: {{ merge.jobId.slice(0,8) }}</n-tag>
        </div>
      </div>
      <div v-if="merge.mergeStatus !== 'completed' && merge.mergeResult?.stderr" class="result-error">
        {{ merge.mergeResult.stderr }}
      </div>
    </n-card>

    <!-- Spec Config/Verify Modal (dual-mode) -->
    <n-modal v-model:show="showSpecModal" preset="card" :title="specMode === 'config' ? '🎯 分辨率/帧率统一配置' : '⚠️ 分辨率/帧率不一致'" style="max-width:720px" :mask-closable="false">
      <div class="spec-combo-list">
        <n-radio-group v-model:value="specSelectedKey">
          <div v-for="(combo, idx) in specCombos" :key="idx" class="spec-combo-row">
            <n-radio :value="combo.key" class="spec-combo-radio">
              <span class="combo-res">{{ combo.resolution }}</span>
              <span class="combo-fps">{{ combo.fps }}fps</span>
              <n-tag size="tiny" :type="combo.count >= 2 ? 'info' : 'default'" style="margin-left:8px">{{ combo.count }}个文件</n-tag>
            </n-radio>
          </div>
        </n-radio-group>
      </div>

      <div style="margin-top:8px">
        <n-checkbox v-model:checked="specSeparateMode">
          <span class="spec-hint">沿用原有参数（各用各的，不强制统一）</span>
        </n-checkbox>
      </div>

      <n-divider style="margin:12px 0" />

      <n-text depth="3" style="font-size:12px;font-weight:600">自定义参数（全局应用）：</n-text>
      <div class="spec-custom-row">
        <n-input-number v-model:value="specCustomW" :min="1" :max="7680" placeholder="宽" size="small" style="width:80px" />
        <span style="margin:0 4px;color:#999">×</span>
        <n-input-number v-model:value="specCustomH" :min="1" :max="4320" placeholder="高" size="small" style="width:80px" />
        <span style="margin:0 8px;color:#999">|</span>
        <n-input-number v-model:value="specCustomFps" :min="1" :max="120" :step="0.01" placeholder="fps" size="small" style="width:80px" />
        <span style="margin-left:4px;font-size:12px;color:#999">fps</span>
      </div>
      <n-space style="margin-top:6px">
        <n-button v-for="p in commonPresets" :key="p.label" size="tiny" secondary @click="applyPreset(p)">{{ p.label }}</n-button>
      </n-space>
      <n-text depth="3" style="font-size:11px;margin-top:4px;display:block">预设：选中后覆盖上方自定义输入</n-text>

      <template #action>
        <n-button @click="onCancelSpec">取消</n-button>
        <n-button type="primary" @click="onConfirmSpec">✅ 确定</n-button>
      </template>
    </n-modal>

    <!-- Duplicate Check Modal (dedup-only) -->
    <n-modal v-model:show="showDupModal" preset="card" title="检测到重复文件" style="max-width:800px" :mask-closable="false">
      <div v-for="(group, gidx) in dupGroups" :key="gidx" class="dup-group">
        <n-divider v-if="gidx > 0" />
        <p class="dup-group-title">重复组 {{ gidx + 1 }} — 请选择保留文件：</p>
        <n-radio-group v-model:value="dupKeep[gidx]">
          <div v-for="item in group" :key="item.index" class="dup-entry">
            <n-radio :value="item.index" :label="item.index">
              #{{ item.index + 1 }} {{ item.name }}
            </n-radio>
            <span class="dup-path">{{ item.path }}</span>
            <div class="dup-match-detail">
              <span v-for="(m, mi) in item.match_detail" :key="mi" class="dup-match-tag">
                与 #{{ m.with_index + 1 }} {{ m.with_name }} 匹配: {{ m.fields.join(', ') }}
              </span>
            </div>
          </div>
        </n-radio-group>
      </div>
      <template #action>
        <n-button @click="showDupModal = false">取消</n-button>
        <n-button type="primary" @click="onConfirmDup">✅ 去重并开始合并</n-button>
      </template>
    </n-modal>

    <!-- Unified Modal (dedup + spec) -->
    <n-modal v-model:show="showUnifiedModal" preset="card" title="📋 合并前核验" style="max-width:850px" :mask-closable="false">
      <!-- Step ❶ -->
      <n-text depth="3" style="font-size:13px;font-weight:600;display:block;margin-bottom:8px">❶ 去重核验</n-text>
      <div v-for="(group, gidx) in unifiedDedupGroups" :key="gidx" class="dup-group">
        <n-divider v-if="gidx > 0" />
        <p class="dup-group-title">重复组 {{ gidx + 1 }} — 请选择保留文件：</p>
        <n-radio-group v-model:value="unifiedDupKeep[gidx]">
          <div v-for="item in group" :key="item.index" class="dup-entry">
            <n-radio :value="item.index" :label="item.index">
              #{{ item.index + 1 }} {{ item.name }}
            </n-radio>
            <span class="dup-path">{{ item.path }}</span>
          </div>
        </n-radio-group>
      </div>

      <n-divider />

      <!-- Step ❷ -->
      <n-text depth="3" style="font-size:13px;font-weight:600;display:block;margin-bottom:8px">❷ 分辨率/帧率统一</n-text>
      <div class="spec-combo-list">
        <n-radio-group v-model:value="specSelectedKey">
          <div v-for="(combo, idx) in specCombos" :key="idx" class="spec-combo-row">
            <n-radio :value="combo.key" class="spec-combo-radio">
              <span class="combo-res">{{ combo.resolution }}</span>
              <span class="combo-fps">{{ combo.fps }}fps</span>
              <n-tag size="tiny" :type="combo.count >= 2 ? 'info' : 'default'" style="margin-left:8px">{{ combo.count }}个文件</n-tag>
            </n-radio>
          </div>
        </n-radio-group>
      </div>
      <div class="spec-custom-row" style="margin-top:10px">
        <n-text depth="3" style="font-size:11px;margin-right:8px">或自定义：</n-text>
        <n-input-number v-model:value="specCustomW" :min="1" :max="7680" placeholder="宽" size="small" style="width:75px" />
        <span style="margin:0 3px;color:#999">×</span>
        <n-input-number v-model:value="specCustomH" :min="1" :max="4320" placeholder="高" size="small" style="width:75px" />
        <span style="margin:0 6px;color:#999">|</span>
        <n-input-number v-model:value="specCustomFps" :min="1" :max="60" :step="0.01" placeholder="fps" size="small" style="width:75px" />
        <span style="margin-left:4px;font-size:11px;color:#999">fps</span>
      </div>

      <n-divider />

      <!-- Step ❸ -->
      <n-text depth="3" style="font-size:13px;font-weight:600;display:block">❸ 开始合并</n-text>
      <n-text depth="3" style="font-size:12px">确认以上参数后点击"确认并合并"按钮</n-text>

      <template #action>
        <n-button @click="onCancelUnified">取消</n-button>
        <n-button type="primary" @click="onConfirmUnified">✅ 确认并合并</n-button>
      </template>
    </n-modal>
  </div>
</template>


import { NCard, NGrid, NGridItem, NFormItem, NSlider, NSelect, NInput, NButton, NAlert, NTag, NIcon, NSwitch, NTooltip, NModal, NTable, NRadioGroup, NRadio, NDivider, NCheckbox, NInputNumber, NSpace, NText, useMessage } from 'naive-ui'
import { CheckmarkCircleOutline, CloseCircleOutline, FolderOpenOutline, PlayOutline, CopyOutline, HelpCircleOutline } from '@vicons/ionicons5'
import { useMergeStore } from '../stores/merge.js'
import { useAppStore } from '../stores/app.js'
import { ref, computed, watch } from 'vue'
import FileSourceCard from './FileSourceCard.vue'

const merge = useMergeStore()
const app = useAppStore()
const message = useMessage()
const presetOptions = merge.presets.map(p => ({ label: p, value: p }))

// ── Switches ──
const unifyResolution = ref(false)
const dedupCheck = ref(true)

// ── Spec Config/Verify Modal (dual-mode) ──
const showSpecModal = ref(false)
const specMode = ref('config')       // 'config' | 'verify'
const specCombos = ref([])           // [{key, resolution, fps, count, files}]
const specSeparateMode = ref(false)  // 沿用原有参数
const specSelectedKey = ref('')
const specCustomW = ref(1920)
const specCustomH = ref(1080)
const specCustomFps = ref(30)
let specResolve = null

const commonPresets = [
  { label: '4K (3840×2160 30fps)', w: 3840, h: 2160, fps: 30 },
  { label: '1080p (1920×1080 30fps)', w: 1920, h: 1080, fps: 30 },
  { label: '1080p 60fps', w: 1920, h: 1080, fps: 60 },
  { label: '720p (1280×720 30fps)', w: 1280, h: 720, fps: 30 },
  { label: '720p 60fps', w: 1280, h: 720, fps: 60 },
]

// ── Duplicate Modal ──
const showDupModal = ref(false)
const dupGroups = ref([])
const dupKeep = ref({})
let dupResolve = null

// ── Unified Modal (dedup + spec) ──
const showUnifiedModal = ref(false)
const unifiedDedupGroups = ref([])
const unifiedDupKeep = ref({})
let unifiedResolve = null

// ── File change tracking ──
let _prevFileCount = 0

// ═══════════════════════════════════════════════
//  Watchers
// ═══════════════════════════════════════════════

// Switch ON → open config dialog immediately
watch(unifyResolution, (val) => {
  if (val && merge.sortOrder.length > 0) {
    openSpecConfig()
  }
})

// New files added → turn switch OFF + toast
watch(() => merge.sortOrder.length, (newLen, oldLen) => {
  if (newLen > oldLen && oldLen > 0 && unifyResolution.value) {
    unifyResolution.value = false
    message.info('已添加新视频，分辨率/帧率统一设置已关闭，请重新开启')
  }
})

// ═══════════════════════════════════════════════
//  Spec Config — build combo list + open modal
// ═══════════════════════════════════════════════

function buildSpecCombos(specResult) {
  const comboMap = new Map()
  for (const f of specResult.files) {
    if (f.error) continue
    const key = `${f.resolution}:${f.fps}`
    if (!comboMap.has(key)) {
      comboMap.set(key, {
        key,
        resolution: f.resolution || '?',
        fps: f.fps || 0,
        count: 0,
        files: [],
      })
    }
    const c = comboMap.get(key)
    c.count++
    c.files.push(f)
  }
  const combos = [...comboMap.values()].sort((a, b) => b.count - a.count)
  // Find the most-common combo (if tie, random)
  let defaultKey = ''
  if (combos.length > 0) {
    const maxCount = combos[0].count
    const topCombos = combos.filter(c => c.count === maxCount)
    const pick = topCombos[Math.floor(Math.random() * topCombos.length)]
    defaultKey = pick.key
  }
  return { combos, defaultKey }
}

async function openSpecConfig() {
  const files = [...merge.sortOrder]
  if (files.length === 0) {
    unifyResolution.value = false
    return
  }
  app.addLog('读取视频分辨率/帧率参数...')
  try {
    const r = await window.vbt?.api.checkVideoSpecs({ files })
    if (!r?.ok) { message.error('读取视频参数失败'); unifyResolution.value = false; return }
    const { combos, defaultKey } = buildSpecCombos(r)
    specCombos.value = combos
    specMode.value = 'config'
    specSelectedKey.value = defaultKey
    specSeparateMode.value = false
    specCustomW.value = 1920; specCustomH.value = 1080; specCustomFps.value = 30
    showSpecModal.value = true
    app.addLog(`发现 ${combos.length} 种参数组合`)
  } catch (e) {
    message.error('读取视频参数失败: ' + (e.message || ''))
    unifyResolution.value = false
  }
}

function applyPreset(p) {
  specCustomW.value = p.w
  specCustomH.value = p.h
  specCustomFps.value = p.fps
}

// ═══════════════════════════════════════════════
//  startMerge — with unified dialog
// ═══════════════════════════════════════════════

async function startMerge() {
  if (merge.files.length < 2) return
  let sortOrder = [...merge.sortOrder]

  // ── Run both checks in parallel ──
  const [dedupR, specR] = await Promise.allSettled([
    dedupCheck.value ? window.vbt?.api.detectDuplicates({ files: sortOrder }) : Promise.resolve(null),
    unifyResolution.value ? window.vbt?.api.checkVideoSpecs({ files: sortOrder }) : Promise.resolve(null),
  ])

  const dedupResult = dedupR.status === 'fulfilled' ? dedupR.value : null
  const specResult = specR.status === 'fulfilled' ? specR.value : null
  const hasDup = dedupResult?.has_duplicates
  const specMismatch = specResult && !specResult.uniform

  // ── Case A: Both dedup + spec mismatch → unified dialog ──
  if (hasDup && specMismatch) {
    unifiedDedupGroups.value = dedupResult.duplicate_groups
    unifiedDupKeep.value = {}
    for (let i = 0; i < dedupResult.duplicate_groups.length; i++) {
      unifiedDupKeep.value[i] = dedupResult.duplicate_groups[i][0].index
    }
    const { combos, defaultKey } = buildSpecCombos(specResult)
    specCombos.value = combos
    specSelectedKey.value = defaultKey
    specSeparateMode.value = false
    specCustomW.value = 1920; specCustomH.value = 1080; specCustomFps.value = 30
    showUnifiedModal.value = true
    await new Promise(resolve => { unifiedResolve = resolve })
    // User confirmed — apply dedup filter
    const removeSet = new Set()
    for (let g = 0; g < unifiedDedupGroups.value.length; g++) {
      const keep = unifiedDupKeep.value[g]
      for (const item of unifiedDedupGroups.value[g]) {
        if (item.index !== keep) removeSet.add(item.index)
      }
    }
    const removed = sortOrder.filter((_, idx) => removeSet.has(idx))
    // Track removed paths for FileSourceCard red styling
    app.dedupRemoved = new Set([...removed.map(r => r.path || r)])
    sortOrder = sortOrder.filter((_, idx) => !removeSet.has(idx))
    if (removed.length > 0) {
      app.addLog(`去重完成: 移除 ${removed.length} 个重复文件`)
      message.info(`已移除 ${removed.length} 个重复文件`)
    }
    if (sortOrder.length < 2) { message.warning('去重后文件数不足 2 个，无法合并'); return }
    return executeMerge(sortOrder)
  }

  // ── Case B: Dedup only ──
  if (hasDup) {
    dupGroups.value = dedupResult.duplicate_groups
    dupKeep.value = {}
    for (let i = 0; i < dedupResult.duplicate_groups.length; i++) {
      dupKeep.value[i] = dedupResult.duplicate_groups[i][0].index
    }
    showDupModal.value = true
    await new Promise(resolve => { dupResolve = resolve })
    const removeSet = new Set()
    for (let g = 0; g < dupGroups.value.length; g++) {
      const keep = dupKeep.value[g]
      for (const item of dupGroups.value[g]) {
        if (item.index !== keep) removeSet.add(item.index)
      }
    }
    const removed = sortOrder.filter((_, idx) => removeSet.has(idx))
    // Track removed paths for FileSourceCard red styling
    app.dedupRemoved = new Set([...removed.map(r => r.path || r)])
    sortOrder = sortOrder.filter((_, idx) => !removeSet.has(idx))
    if (removed.length > 0) {
      app.addLog(`去重完成: 移除 ${removed.length} 个重复文件`)
      message.info(`已移除 ${removed.length} 个重复文件`)
    }
    if (sortOrder.length < 2) { message.warning('去重后文件数不足 2 个，无法合并'); return }
    return executeMerge(sortOrder)
  }

  // ── Case C: Spec mismatch only ──
  if (specMismatch) {
    const { combos, defaultKey } = buildSpecCombos(specResult)
    specCombos.value = combos
    specMode.value = 'verify'
    specSelectedKey.value = defaultKey
    specSeparateMode.value = false
    specCustomW.value = 1920; specCustomH.value = 1080; specCustomFps.value = 30
    showSpecModal.value = true
    await new Promise(resolve => { specResolve = resolve })
    return executeMerge(sortOrder)
  }

  // ── Case D: Neither → merge directly ──
  if (dedupCheck.value) app.addLog('去重核验通过: 无重复文件')
  if (unifyResolution.value) app.addLog('分辨率/帧率核验通过: 全部一致')
  return executeMerge(sortOrder)
}

// ═══════════════════════════════════════════════
//  Resolve target resolution & framerate
// ═══════════════════════════════════════════════

function resolveTargetParams() {
  let targetW = null, targetH = null, targetFps = null

  if (!unifyResolution.value || specSeparateMode.value) {
    // Keep original params (no unification)
    return { targetW, targetH, targetFps }
  }

  // Custom mode: use the custom input values
  if (!specSelectedKey.value) {
    targetW = specCustomW.value || null
    targetH = specCustomH.value || null
    targetFps = specCustomFps.value || null
    if (targetW && targetH) app.addLog(`目标分辨率(自定义): ${targetW}x${targetH}, 目标帧率: ${targetFps}fps`)
    return { targetW, targetH, targetFps }
  }

  // Combo mode: parse selected key "WxH:fps"
  const parts = specSelectedKey.value.split(':')
  const res = (parts[0] || '?x?').split('x')
  targetW = parseInt(res[0]) || null
  targetH = parseInt(res[1]) || null
  targetFps = parseFloat(parts[1]) || null
  if (targetW && targetH) app.addLog(`目标分辨率: ${targetW}x${targetH}, 目标帧率: ${targetFps}fps`)
  return { targetW, targetH, targetFps }
}

// ═══════════════════════════════════════════════
//  Execute Merge
// ═══════════════════════════════════════════════

async function executeMerge(sortOrder) {
  const { targetW, targetH, targetFps } = resolveTargetParams()

  merge.reset(); merge.mergeStatus = 'running'
  app.addLog('开始合并...')
  const payload = JSON.parse(JSON.stringify({
    directories: [], extra_files: sortOrder, sort_order: sortOrder,
    output_name: merge.mergeConfig.outputName || 'merged',
    preset: merge.mergeConfig.preset, crf: merge.mergeConfig.crf,
    target_width: targetW, target_height: targetH, target_fps: targetFps,
  }))
  app.addLog(`待合并: ${sortOrder.length} 个文件`, 'info')
  try {
    const startResp = await window.vbt?.api.mergeAll(payload)
    if (!startResp?.ok || !startResp?.job_id) {
      merge.mergeStatus = 'failed'; merge.mergeResult = { stderr: startResp?.stderr || '未能获取 job_id' }
      app.addLog(`合并失败: ${merge.mergeResult.stderr}`, 'error'); return
    }
    merge.jobId = startResp.job_id
    app.processingJob = { jobId: startResp.job_id, stage: '处理中', progress: 0, eta: '' }
    app.addLog(`Job: ${startResp.job_id} 处理中...`)
    const deadline = Date.now() + 3600_000
    while (Date.now() < deadline) {
      await new Promise(r => setTimeout(r, 2000))
      const jr = await window.vbt?.api.jobStatus(startResp.job_id)
      if (!jr) continue
      merge.mergeProgress = jr.progress || 0
      app.processingJob.progress = merge.mergeProgress
      app.processingJob.stage = jr.stage || '处理中...'
      if (jr.status !== 'running') {
        merge.mergeStatus = jr.status === 'completed' ? 'completed' : 'failed'
        merge.mergeResult = { output_path: jr.output_path, stderr: jr.stderr }
        app.processingJob = null
        if (jr.status === 'completed') { app.addLog(`合并完成! ${jr.output_path}`); message.success('合并完成!') }
        else { app.addLog(`合并失败: ${jr.stderr || ''}`, 'error'); message.error('合并失败') }
        return
      }
    }
    merge.mergeStatus = 'failed'; merge.mergeResult = { stderr: '合并超时' }; app.processingJob = null
  } catch (e) {
    merge.mergeStatus = 'failed'; merge.mergeResult = { stderr: e.message }; app.processingJob = null
    app.addLog(`合并异常: ${e.message}`, 'error')
  }
}

// ═══════════════════════════════════════════════
//  Modal Handlers
// ═══════════════════════════════════════════════

function onConfirmSpec() {
  if (specMode.value === 'config') {
    // Config mode: just save the setting, apply on next merge
    app.addLog(`分辨率/帧率统一已配置: ${specSelectedKey.value || '自定义'}`)
  }
  showSpecModal.value = false
  if (specResolve) { specResolve(true); specResolve = null }
}

function onCancelSpec() {
  if (specMode.value === 'config') {
    // Opening config dialog and cancelling → turn switch back off
    unifyResolution.value = false
  }
  showSpecModal.value = false
  if (specResolve) { specResolve(true); specResolve = null }
}

function onConfirmDup() {
  showDupModal.value = false
  if (dupResolve) { dupResolve(true); dupResolve = null }
}

function onConfirmUnified() {
  showUnifiedModal.value = false
  if (unifiedResolve) { unifiedResolve(true); unifiedResolve = null }
}

function onCancelUnified() {
  showUnifiedModal.value = false
  if (unifiedResolve) { unifiedResolve(false); unifiedResolve = null }
}

function openOutput() {
  if (merge.mergeResult?.output_path) window.vbt?.shell.showItemInFolder(merge.mergeResult.output_path)
}

async function copyPath() {
  try {
    await navigator.clipboard.writeText(merge.mergeResult?.output_path || '')
    message.success('地址已复制到剪贴板')
  } catch { message.error('复制失败') }
}

function openFile() {
  if (merge.mergeResult?.output_path) window.vbt?.shell.openPath(merge.mergeResult.output_path)
}


/* style */
//---
/* template */
          </n-button>
        </div>
        <div class="sort-footer">
          <span class="footer-hint">拖拽排序 · 拖入新文件到此处添加</span>
        </div>
      </div>

      <!-- Right: Action Sidebar -->
      <div class="action-sidebar">
        <n-icon size="22" color="#18a058"><cloud-upload-outline /></n-icon>
        <span class="sidebar-label">视频文件</span>
        <n-button size="tiny" secondary block @click.stop="onSelectFiles">📁 选择文件</n-button>
        <n-button size="tiny" secondary block @click.stop="onSelectFolder" :loading="folderLoading">📂 选文件夹</n-button>
        <n-divider style="margin:4px 0" />
        <n-button size="tiny" secondary block @click="onLoadMeta" :loading="metaLoading" :disabled="metaLoading">📋 元信息</n-button>

        <n-popover trigger="click" :show="audioPopShow" @update:show="audioPopShow = $event" placement="left" :show-arrow="false" :width="240">
          <template #trigger>
            <n-button size="tiny" secondary block :loading="audioExtracting" :disabled="audioExtracting || sortOrder.length === 0">🎵 提取音频</n-button>
          </template>
          <div class="popover-form">
            <div class="popover-title">🎵 提取音频</div>
            <div class="popover-section">
              <span class="popover-label">格式</span>
              <n-radio-group v-model:value="audioFormat" size="small">
                <n-radio value="m4a">M4A</n-radio>
                <n-radio value="mp3">MP3</n-radio>
              </n-radio-group>
            </div>
            <div class="popover-section">
              <span class="popover-label">采样率</span>
              <n-select v-model:value="audioSampleRate" :options="[{label:'48000 Hz',value:48000},{label:'44100 Hz',value:44100},{label:'22050 Hz',value:22050},{label:'16000 Hz',value:16000}]" size="tiny" />
            </div>
            <div class="popover-section">
              <span class="popover-label">声道</span>
              <n-select v-model:value="audioChannels" :options="[{label:'2 立体声',value:2},{label:'1 单声道',value:1},{label:'6 环绕',value:6}]" size="tiny" />
            </div>
            <div class="popover-section">
              <span class="popover-label">码率</span>
              <n-select v-model:value="audioBitrate" :options="[{label:'192k',value:'192k'},{label:'128k',value:'128k'},{label:'256k',value:'256k'}]" size="tiny" />
            </div>
            <div class="popover-foot">
              <n-button size="tiny" text @click="audioPopShow = false">取消</n-button>
              <n-button size="tiny" type="primary" @click="onExtractAudio()">✅ 确定</n-button>
            </div>
          </div>
        </n-popover>

        <n-popover trigger="click" :show="textPopShow" @update:show="textPopShow = $event" placement="left" :show-arrow="false" :width="240">
          <template #trigger>
            <n-button size="tiny" secondary block :loading="textTranscribing" :disabled="textTranscribing || sortOrder.length === 0">📝 提取文案</n-button>
          </template>
          <div class="popover-form">
            <div class="popover-title">📝 提取文案</div>
            <div class="popover-section checkbox-row">
              <n-checkbox v-model:checked="textWithTimestamps">包含时间戳</n-checkbox>
            </div>
            <div class="popover-section checkbox-row">
              <n-checkbox v-model:checked="textRoleDetection">识别角色</n-checkbox>
            </div>
            <div class="popover-foot">
              <n-button size="tiny" text @click="textPopShow = false">取消</n-button>
              <n-button size="tiny" type="primary" @click="onTranscribeText()">✅ 确定</n-button>
            </div>
          </div>
        </n-popover>

        <n-divider style="margin:4px 0" />

        <n-popselect v-model:value="autoSortMode" :options="autoSortModes" @update:value="onAutoSort" trigger="click" :disabled="sortOrder.length < 2" size="small">
          <n-button size="tiny" secondary block :disabled="sortOrder.length < 2">🔄 自动排序</n-button>
        </n-popselect>

        <n-button size="tiny" secondary block @click="onAiSort" :loading="aiSorting" :disabled="aiSorting || sortOrder.length < 2">🤖 AI排序</n-button>
      </div>
    </div>

    <!-- ============ Hover Tooltip (2s delayed close, interactive) ============ -->
    <div v-if="tooltip.visible" class="file-tooltip"
      :style="{ top: tooltip.y + 'px', left: tooltip.x + 'px' }"
      @mouseenter="keepTooltip" @mouseleave="hideTooltip">
      <div class="tooltip-row"><strong>{{ tooltip.name }}</strong></div>
      <div class="tooltip-row path clickable" @click="openTooltipFolder(tooltip.path)" title="点击打开所在文件夹">
        {{ tooltip.path }}
      </div>
      <div v-if="tooltip.audioPath" class="tooltip-row artifact-row">🎵 {{ tooltip.audioName }} <n-button size="tiny" text type="primary" @click="openTooltipFile(tooltip.audioPath)">打开</n-button></div>
      <div v-if="tooltip.textPath" class="tooltip-row artifact-row">📝 {{ tooltip.textName }} <n-button size="tiny" text type="primary" @click="openTooltipFile(tooltip.textPath)">打开</n-button></div>
      <n-button size="tiny" text type="primary" @click="copyTooltip">
        <template #icon><n-icon size="14"><copy-outline /></n-icon></template>
        复制路径
      </n-button>
    </div>

    <!-- ============ Thumbnail Preview Floating ============ -->
    <div v-if="thumbPreview.visible" class="thumb-popover"
      :style="{ top: thumbPreview.y + 'px', left: thumbPreview.x + 'px' }"
      @mouseenter="keepThumb" @mouseleave="hideThumb">
      <img v-if="thumbData[thumbPreview.path]" :src="thumbData[thumbPreview.path]"
        style="width:240px; display:block; border-radius:4px" alt="thumbnail" />
      <div v-else style="padding:16px 24px; text-align:center">
        <n-spin size="small" /><span style="margin-left:8px; font-size:12px; color:#999">提取中...</span>
      </div>
    </div>

    <!-- ============ Metadata Popover Table ============ -->
    <n-modal v-model:show="metaModal" preset="card" title="📋 视频元信息" style="max-width:700px" :mask-closable="true">
      <n-data-table v-if="metaRows.length" :columns="metaColumns" :data="metaRows" size="small" :bordered="false" max-height="400" />
      <n-empty v-else description="暂无元信息数据" />
    </n-modal>
  </div>
</template>


import { ref, computed } from 'vue'
import { NIcon, NButton, NDivider, NModal, NDataTable, NEmpty, NPopselect, NPopover, NCheckbox, NRadioGroup, NRadio, NSelect, NSpin, useMessage } from 'naive-ui'
import { CloudUploadOutline, CloseOutline, MenuOutline, CopyOutline, ImageOutline } from '@vicons/ionicons5'
import { useMergeStore } from '../stores/merge.js'
import { useAppStore } from '../stores/app.js'

const merge = useMergeStore()
const app = useAppStore()
const message = useMessage()

// ── State ──
const dragOver = ref(false)
const folderLoading = ref(false)
const metaLoading = ref(false)
const metaModal = ref(false)
const metaData = ref({})
const aiSorting = ref(false)
const autoSortMode = ref(null)

// Popover visibility
const audioPopShow = ref(false)
const textPopShow = ref(false)

// Audio extraction
const audioExtracting = ref(false)
const audioFormat = ref('m4a')
const audioSampleRate = ref(48000)
const audioChannels = ref(2)
const audioBitrate = ref('192k')
const audioResults = ref({})

// Text transcription
const textTranscribing = ref(false)
const textWithTimestamps = ref(true)
const textRoleDetection = ref(false)
const textResults = ref({})

const autoSortModes = [
  { label: '📋 常规通用排序（推荐）', value: 'general' },
  { label: '📅 文件名含日期/序号', value: 'filename-date' },
  { label: '⏱️ 强制时间排序', value: 'time-first' },
  { label: '📁 按文件夹归类优先', value: 'folder-first' },
  { label: '🔤 时间缺失，纯文件名排序', value: 'name-only' },
]

// Drag sort
const dragIdx = ref(-1)
const dragOverIdx = ref(-1)

// Multi-select
const selectedPaths = ref(new Set())
const lastClickedIdx = ref(-1)
const multiDragIndices = ref([])

// Tooltip (2s delayed close)
let tooltipTimer = null
const tooltip = ref({ visible: false, x: 0, y: 0, name: '', path: '' })

// Thumbnail preview
const thumbPreview = ref({ visible: false, x: 0, y: 0, path: '' })
const thumbData = ref({})
let thumbTimer = null

// ── Computed ──
const sortOrder = computed(() => merge.sortOrder)

const metaColumns = [
  { title:'文件', key:'name', width:160, ellipsis:{tooltip:true} },
  { title:'分辨率', key:'resolution', width:90 },
  { title:'编码', key:'codec', width:70 },
  { title:'帧率', key:'fps', width:55 },
  { title:'时长', key:'duration', width:65 },
  { title:'初创时间', key:'created', width:140 },
  { title:'音频', key:'audio', width:60 },
]

const metaRows = computed(() => {
  return Object.entries(metaData.value).map(([path, m]) => ({
    name: m.name || path.split(/[\\/]/).pop(),
    resolution: m.width && m.height ? `${m.width}x${m.height}` : '',
    codec: m.codec_name || '',
    fps: m.fps ? `${m.fps}fps` : '',
    duration: m.duration ? toMSS(m.duration) : '',
    created: m.created_time ? fmtISO(m.created_time) : '',
    audio: m.has_audio ? (m.audio_codec || '有') : '无',
  }))
})

// ── Helpers ──
const VIDEO_EXTS = new Set(['mp4','mov','avi','mkv','webm','flv','wmv','m4v','ts'])

function isVideo(p) { return VIDEO_EXTS.has(p.split('.').pop()?.toLowerCase()) }
function formatFileObj(fp, fs) { const n=fp.split(/[\\/]/).pop(); return {name:n, path:fp, size:fs||0, duration:'', resolution:''} }
function fileName(p) { return p.split('\\').pop() || p.split('/').pop() || p }
function isDedupRemoved(p) {
  if (!app.dedupRemoved) return false
  if (app.dedupRemoved instanceof Set) return app.dedupRemoved.has(p)
  // compatibility: if dedupRemoved is an array
  return Array.isArray(app.dedupRemoved) && app.dedupRemoved.includes(p)
}
function fileMetaLine(p) {
  const f = merge.files.find(x => x.path === p)
  if (!f) return ''
  const m = metaData.value[p]
  const parts = []
  if (m?.created_time) parts.push(fmtDateTime(m.created_time))
  if (m?.width && m?.height) parts.push(`${m.width}x${m.height}`)
  if (f.size) parts.push(fmtSize(f.size))
  // MD5 snippet
  if (m?.md5) parts.push('#' + m.md5.slice(0, 8))
  // Audio/text status
  const ar = audioResults.value[p]
  const tr = textResults.value[p]
  if (ar?.success) parts.push('🎵')
  else if (ar && !ar.success) parts.push('🎵⚠️')
  if (tr?.success) parts.push('📝')
  else if (tr && !tr.success) parts.push('📝⚠️')
  return parts.join(' · ')
}
function fmtDateTime(iso) {
  if (!iso) return ''
  try {
    const d = new Date(iso)
    const pad = n => String(n).padStart(2, '0')
    return `${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
  } catch { return iso }
}
function fmtSize(b) { if(!b) return ''; const u=['B','KB','MB','GB']; let i=0,s=b; while(s>=1024&&i<3){s/=1024;i++}; return `${s.toFixed(i===0?0:1)} ${u[i]}` }
function toMSS(s) { const m=Math.floor(s/60), sec=Math.floor(s%60); return `${m}:${String(sec).padStart(2,'0')}` }
function fmtISO(iso) {
  if (!iso) return ''
  try {
    const d = new Date(iso)
    const pad = n => String(n).padStart(2, '0')
    return `${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
  } catch { return iso }
}

// ── Auto Sort ──
function _dirOf(p) { const parts = p.replace(/\\/g, '/').split('/'); parts.pop(); return parts.join('/') || '.' }
function _nameOf(p) { return p.split(/[\\/]/).pop() || '' }
function _getCreated(p) {
  const m = metaData.value[p]
  if (!m?.created_time) return null
  return new Date(m.created_time).getTime()
}

/** Extract date-like tokens from filename (e.g. 20260517, 2026-05-17, _0517_) */
function _extractFileDate(name) {
  // Pattern: YYYYMMDD or YYYY-MM-DD or YYYY_MM_DD
  const m = name.match(/(\d{4})[\-\_\.](\d{1,2})[\-\_\.](\d{1,2})/)
  if (m) return new Date(+m[1], +m[2]-1, +m[3]).getTime() || null
  // Pattern: YYYYMMDD (8 consecutive digits)
  const m2 = name.match(/(?<![\d])(\d{4})(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])(?![\d])/)
  if (m2) return new Date(+m2[1], +m2[2]-1, +m2[3]).getTime() || null
  return null
}

/** Extract sequence number from filename (e.g. _01_, _001, ep12, 第3集) */
function _extractSeqNum(name) {
  const patterns = [
    /[_\-\s.]?(\d{2,4})[_\-\s.]?(?=\D|$)/,   // _01_, _001_
    /[Ee][Pp]?(\d{1,4})(?![\d])/,                   // ep12, EP3
    /[第\u7B2C](\d{1,4})[\u96C6\u8BDD\u7AE0]/,       // 第3集
  ]
  for (const pat of patterns) {
    const m = name.match(pat)
    if (m) return parseInt(m[1], 10)
  }
  return null
}

async function onAutoSort(mode) {
  if (!mode || sortOrder.value.length < 2) return
  app.addLog(`自动排序 (${mode})...`)

  // If no metadata, fetch it first
  if (Object.keys(metaData.value).length === 0) {
    app.addLog('未检测到元信息，自动获取中...')
    await _fetchMetaSilent()
  }

  const paths = [...sortOrder.value]
  let sorted

  switch (mode) {
    case 'general':
      sorted = _sortGeneral(paths)
      break
    case 'filename-date':
      sorted = _sortFilenameDate(paths)
      break
    case 'time-first':
      sorted = _sortTimeFirst(paths)
      break
    case 'folder-first':
      sorted = _sortFolderFirst(paths)
      break
    case 'name-only':
      sorted = _sortNameOnly(paths)
      break
    default:
      return
  }

  merge.reorder(sorted)
  app.addLog(`自动排序完成，模式: ${mode}`)
  message.success('自动排序完成')
}

async function _fetchMetaSilent() {
  try {
    const r = await window.vbt?.api.videoMeta({ paths: JSON.parse(JSON.stringify(sortOrder.value)) })
    if (r?.ok && r?.meta?.files) {
      const map = {}
      for (const m of r.meta.files) {
        if (m.path) map[m.path] = { ...m, name: fileName(m.path) }
      }
      metaData.value = map
      app.addLog(`元信息已加载: ${r.meta.files.length} 个文件`)
    }
  } catch (e) {
    app.addLog(`元信息获取失败: ${e.message}`, 'error')
  }
}

// Mode 1: 常规通用排序 — 按文件夹分组 → 文件夹内按创建时间 → 缺失则文件名字典序
function _sortGeneral(paths) {
  return paths.slice().sort((a, b) => {
    const da = _dirOf(a), db = _dirOf(b)
    if (da !== db) return da.localeCompare(db)
    const ta = _getCreated(a), tb = _getCreated(b)
    if (ta != null && tb != null && ta !== tb) return ta - tb
    if (ta != null) return -1
    if (tb != null) return 1
    return _nameOf(a).localeCompare(_nameOf(b), 'zh-CN')
  })
}

// Mode 2: 文件名含日期/序号 — 文件名日期优先 → 序号 → 创建时间兜底 → 文件夹分组
function _sortFilenameDate(paths) {
  return paths.slice().sort((a, b) => {
    const na = _nameOf(a), nb = _nameOf(b)
    const da = _extractFileDate(na), db = _extractFileDate(nb)
    if (da != null && db != null && da !== db) return da - db
    const sa = _extractSeqNum(na), sb = _extractSeqNum(nb)
    if (sa != null && sb != null && sa !== sb) return sa - sb
    if (da != null && db == null) return -1
    if (da == null && db != null) return 1
    const ta = _getCreated(a), tb = _getCreated(b)
    if (ta != null && tb != null && ta !== tb) return ta - tb
    const fa = _dirOf(a), fb = _dirOf(b)
    return fa.localeCompare(fb) || _nameOf(a).localeCompare(_nameOf(b), 'zh-CN')
  })
}

// Mode 3: 文件名混乱 — 强制创建时间 → 同时间按文件夹 → 同文件夹按文件名
function _sortTimeFirst(paths) {
  return paths.slice().sort((a, b) => {
    const ta = _getCreated(a), tb = _getCreated(b)
    if (ta != null && tb != null && ta !== tb) return ta - tb
    if (ta != null) return -1
    if (tb != null) return 1
    const da = _dirOf(a), db = _dirOf(b)
    if (da !== db) return da.localeCompare(db)
    return _nameOf(a).localeCompare(_nameOf(b), 'zh-CN')
  })
}

// Mode 4: 按文件夹归类 — 文件夹字典序 → 文件夹内创建时间 → 文件名
function _sortFolderFirst(paths) {
  return paths.slice().sort((a, b) => {
    const da = _dirOf(a), db = _dirOf(b)
    if (da !== db) return da.localeCompare(db)
    const ta = _getCreated(a), tb = _getCreated(b)
    if (ta != null && tb != null && ta !== tb) return ta - tb
    if (ta != null) return -1
    if (tb != null) return 1
    return _nameOf(a).localeCompare(_nameOf(b), 'zh-CN')
  })
}

// Mode 5: 时间缺失/损坏 — 文件夹分组 → 文件名字典序
function _sortNameOnly(paths) {
  return paths.slice().sort((a, b) => {
    const da = _dirOf(a), db = _dirOf(b)
    if (da !== db) return da.localeCompare(db)
    return _nameOf(a).localeCompare(_nameOf(b), 'zh-CN')
  })
}

// ── Tooltip ──
function showTooltip(e, path) {
  const f = merge.files.find(x => x.path === path)
  const ar = audioResults.value[path]
  const tr = textResults.value[path]
  tooltip.value = {
    visible: true, x: e.clientX + 12, y: e.clientY + 8,
    name: f?.name || fileName(path), path,
    audioPath: ar?.audio_path || '', audioName: ar?.audio_path ? fileName(ar.audio_path) : '',
    textPath: tr?.text_path || '', textName: tr?.text_path ? fileName(tr.text_path) : '',
  }
}
function openTooltipFile(p) { if (p) window.vbt?.shell.openPath(p) }
function hideTooltip() {
  clearTimeout(tooltipTimer)
  tooltipTimer = setTimeout(() => { tooltip.value.visible = false }, 2000)
}
function keepTooltip() { clearTimeout(tooltipTimer) }
function openTooltipFolder(p) {
  if (!p) return
  const d = p.replace(/\\/g, '\\').split('\\')
  d.pop()
  window.vbt?.shell.showItemInFolder(d.join('\\'))
}
async function copyTooltip() {
  const t = tooltip.value
  try { await navigator.clipboard.writeText(`文件名: ${t.name}\n路径: ${t.path}`); message.success('已复制') }
  catch { message.error('复制失败') }
  hideTooltip()
}

// ── File Operations ──
async function onSelectFiles() {
  const vbt = window.vbt
  if (!vbt?.dialog) { message.warning('仅 Electron 环境支持'); return }
  const res = await vbt.dialog.selectVideoFiles()
  if (res.canceled || !res.files?.length) return
  addFiles(res.files.map(p => formatFileObj(p)))
}

async function onSelectFolder() {
  const vbt = window.vbt
  if (!vbt?.dialog) { message.warning('仅 Electron 环境支持'); return }
  folderLoading.value = true
  try {
    const res = await vbt.dialog.selectFolder()
    if (res.canceled || !res.path) return
    const listing = await vbt.api.listFiles({ directory: res.path })
    if (!listing?.ok || !listing?.files) { message.warning('无法列出文件夹内容'); return }
    const vids = listing.files.filter(f => isVideo(f.name||f.path||'')).map(f => ({name:f.name,path:f.path,size:f.size||0,duration:'',resolution:''}))
    if (vids.length===0) { message.info('该文件夹中没有视频文件'); return }
    addFiles(vids)
  } catch(e) { message.error(`文件夹加载失败: ${e.message}`) }
  finally { folderLoading.value = false }
}

function onDrop(e) {
  dragOver.value = false
  const dt = e.dataTransfer
  // Distinguish: external files have files; internal sort sets text/plain
  if (dt.files.length > 0) {
    const objs = Array.from(dt.files).filter(f => isVideo(f.path||f.name)).map(f => formatFileObj(f.path||`D:\\${f.name}`, f.size))
    if (objs.length) addFiles(objs)
    return
  }
  // Internal sort drop is handled by onSortDrop
}

function addFiles(newFiles) {
  const before = merge.files.length
  const paths = newFiles.map(f => f.path)
  merge.addFiles(newFiles)
  const added = merge.files.length - before
  if (added > 0) { app.addLog(`已添加 ${added} 个视频文件`); message.success(`已添加 ${added} 个视频文件`) }
  // Auto-compute hashes + bind metadata for new files
  if (added > 0 && paths.length > 0) {
    window.vbt?.api.computeHashes({ files: paths }).then(r => {
      if (r?.ok) {
        const ok = Object.values(r.hashes || {}).filter(v => v.md5).length
        if (ok > 0) app.addLog(`已计算 ${ok} 个文件的哈希校验值 (MD5/SHA256)`)
      }
      // Then auto-bind metadata under MD5 key
      return window.vbt?.api.metaBind({ files: paths })
    }).then(r => {
      if (r?.ok && r.total > 0) {
        const bound = Object.values(r.bound || {}).filter(v => v).length
        if (bound > 0) app.addLog(`已绑定 ${bound} 个文件的元信息`)
      }
    }).catch(() => {})
  }
}

function onRemove(path) {
  merge.removeFile(path)
  app.addLog(`已移除: ${fileName(path)}`)
}

// ── Sort Drag ──
function onSortDragStart(e, idx) { dragIdx.value = idx; e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', String(idx)) }
function onSortDragOver(e, idx) { dragOverIdx.value = idx }
function onSortDrop(e, toIdx) {
  dragOverIdx.value = -1
  const fromIdx = dragIdx.value
  dragIdx.value = -1
  if (fromIdx === toIdx || fromIdx < 0) return
  merge.moveFile(fromIdx, toIdx)
}

// ── Metadata ──
async function onLoadMeta() {
  if (sortOrder.value.length === 0) return
  metaLoading.value = true
  const total = sortOrder.value.length
  try {
    const r = await window.vbt?.api.videoMeta({ paths: JSON.parse(JSON.stringify(sortOrder.value)) })
    if (!r?.ok || !r?.meta?.files) { message.error('元信息获取失败'); return }
    const map = {}
    for (const m of r.meta.files) {
      if (m.path) map[m.path] = { ...m, name: fileName(m.path) }
    }
    metaData.value = map
    const loaded = r.meta.files.length
    metaModal.value = true
    if (loaded === total) { message.success('已提交视频文件已完成元信息获取') }
    else if (loaded > 0) { message.warning('仅部分视频文件获取元信息') }
    else { message.error('元信息获取失败') }
    app.addLog(`元信息已读取: ${loaded} / ${total} 个文件`)
  } catch(e) { message.error('元信息获取失败'); app.addLog(`元信息异常: ${e.message}`, 'error') }
  finally { metaLoading.value = false }
}

// ── AI Sort ──
async function onAiSort() {
  if (sortOrder.value.length < 2) return
  const cfg = app.llmConfig
  if (!cfg?.apiKey) { message.warning('请先在设置中配置 LLM API Key'); return }
  aiSorting.value = true
  app.addLog('AI 排序: 开始提取音频 + 语音转文字...')
  try {
    const filePaths = JSON.parse(JSON.stringify(sortOrder.value))
    const plainCfg = JSON.parse(JSON.stringify(cfg))
    const res = await window.vbt?.api.llmSort(filePaths, plainCfg)
    if (!res?.ok || !res?.sorted) { message.error(`AI 排序失败: ${res?.stderr || '未知错误'}`); app.addLog(`AI 排序失败: ${res?.stderr || ''}`, 'error'); return }

    const sortedPaths = res.sorted.map(name => {
      const found = merge.files.find(f => f.path.split(/[\\/]/).pop() === name)
      return found?.path || name
    })
    merge.reorder(sortedPaths)

    // Report phases
    const phases = res.phases?.join(' → ') || ''
    const modeInfo = res.mode === 'content' ? '内容分析排序' : '回退到文件名排序'
    app.addLog(`AI 排序完成 [${modeInfo}] ${phases} | ${sortedPaths.length} 个文件`)
    if (res.fallback_reason) app.addLog(`AI 排序回退原因: ${res.fallback_reason}`, 'warning')
    if (res.audio_errors?.length) app.addLog(`音频提取失败: ${res.audio_errors.join(', ')}`, 'warning')
    if (res.text_errors?.length) app.addLog(`转写失败: ${res.text_errors.join(', ')}`, 'warning')
    message.success(`AI 排序完成 [${modeInfo}]`)
  } catch(e) { message.error(`AI 排序异常: ${e.message}`); app.addLog(`AI 排序异常: ${e.message}`, 'error') }
  finally { aiSorting.value = false }
}

// ── Extract Audio ──
async function onExtractAudio() {
  if (sortOrder.value.length === 0) { message.warning('请先添加视频文件'); return }
  audioExtracting.value = true
  const payload = {
    files: JSON.parse(JSON.stringify(sortOrder.value)),
    format: audioFormat.value,
    sample_rate: audioSampleRate.value,
    channels: audioChannels.value,
    bitrate: audioBitrate.value,
  }
  app.addLog(`🎵 音频提取中... 格式: ${audioFormat.value.toUpperCase()}`)
  try {
    const r = await window.vbt?.api.extractAudio(payload)
    if (!r) { message.error('API 无响应'); return }
    const map = { ...audioResults.value }
    let okCount = 0; let failCount = 0
    const failNames = []
    for (const item of r.results) {
      map[item.video_path] = { audio_path: item.audio_path, success: item.success, error: item.error || '' }
      if (item.success) {
        okCount++
        app.addLog(`  ✅ ${fileName(item.video_path)} → ${fileName(item.audio_path)}`)
      } else {
        failCount++
        const name = fileName(item.video_path)
        failNames.push(name)
        app.addLog(`  ❌ ${name}: ${item.error || '提取失败'}`, 'error')
        message.warning(`${name} 无有效音频，提取失败，已跳过该文件`)
      }
    }
    audioResults.value = map
    app.addLog(`🎵 音频提取任务已完成: ${okCount} 成功, ${failCount} 失败`)
    message.success(`音频提取任务已完成: ${okCount} 成功, ${failCount} 失败`)
    // Save record
    await window.vbt?.api.saveRecord({
      task_type: 'audio-extract',
      description: `音频提取: ${okCount} 成功, ${failCount} 失败`,
      input_count: sortOrder.value.length,
      outputs: r.results.filter(x => x.success).map(x => ({ name: fileName(x.audio_path), path: x.audio_path, type: 'audio' })),
      status: okCount > 0 ? 'completed' : 'failed',
    })
  } catch (e) {
    app.addLog(`音频提取异常: ${e.message}`, 'error')
    message.error(`音频提取失败: ${e.message}`)
  } finally { audioExtracting.value = false; audioPopShow.value = false }
}

// ── Transcribe Text ──
async function onTranscribeText() {
  if (sortOrder.value.length === 0) { message.warning('请先添加视频文件'); return }
  textTranscribing.value = true
  const payload = {
    files: JSON.parse(JSON.stringify(sortOrder.value)),
    with_timestamps: textWithTimestamps.value,
    role_detection: textRoleDetection.value,
  }
  const modeText = [textWithTimestamps.value ? '含时间戳' : '无时间戳', textRoleDetection.value ? '角色识别' : ''].filter(Boolean).join(', ')
  app.addLog(`📝 语音转文字中... ${modeText}`)
  try {
    const r = await window.vbt?.api.transcribeText(payload)
    if (!r) { message.error('API 无响应'); return }
    const map = { ...textResults.value }
    let okCount = 0; let failCount = 0
    const failNames = []
    for (const item of r.results) {
      map[item.video_path] = { text_path: item.text_path, audio_path: item.audio_path, success: item.success, error: item.error || '' }
      if (item.success) {
        okCount++
        app.addLog(`  ✅ ${fileName(item.video_path)} → ${fileName(item.text_path)}`)
      } else {
        failCount++
        const name = fileName(item.video_path)
        failNames.push(name)
        app.addLog(`  ❌ ${name}: ${item.error || '转译失败'}`, 'error')
        message.warning(`${name} 无有效声音/声音模糊，转译失败，已跳过该文件`)
      }
    }
    textResults.value = map
    app.addLog(`📝 语音转文字任务已完成: ${okCount} 成功, ${failCount} 失败`)
    message.success(`语音转文字任务已完成: ${okCount} 成功, ${failCount} 失败`)
    // Role detection notification
    if (r.role_failed) {
      message.warning('角色识别功能不可用（需配置 pyannote），已执行无角色标注的文本提取')
      app.addLog('角色识别不可用，已退回到无角色模式', 'warning')
    }
    // Save record
    await window.vbt?.api.saveRecord({
      task_type: 'text-transcribe',
      description: `语音转文字: ${okCount} 成功, ${failCount} 失败 (${modeText})`,
      input_count: sortOrder.value.length,
      outputs: r.results.filter(x => x.success).map(x => ({ name: fileName(x.text_path), path: x.text_path, type: 'text' })),
      status: okCount > 0 ? 'completed' : 'failed',
    })
  } catch (e) {
    app.addLog(`语音转文字异常: ${e.message}`, 'error')
    message.error(`语音转文字失败: ${e.message}`)
  } finally { textTranscribing.value = false; textPopShow.value = false }
}

// ── Multi-select & Double-click ──
function onRowClick(e, idx, path) {
  if (e.ctrlKey || e.metaKey) {
    const s = new Set(selectedPaths.value)
    if (s.has(path)) s.delete(path); else s.add(path)
    selectedPaths.value = s
  } else {
    selectedPaths.value = new Set()
  }
}

function onDoubleClick(path) {
  if (isVideo(path)) window.vbt?.shell.openPath(path)
}

// ── Thumbnail ──
function showThumb(e, path) {
  if (!isVideo(path)) return
  clearTimeout(thumbTimer)
  thumbTimer = setTimeout(async () => {
    try {
      const r = await window.vbt?.api.thumbnailPreview({ file: path, size: 'small' })
      if (r?.ok) {
        thumbData.value[path] = r.base64
        thumbPreview.value = { visible: true, x: e.clientX + 12, y: e.clientY + 8, path }
      }
    } catch {}
  }, 500)
}

function hideThumb() {
  clearTimeout(thumbTimer)
  thumbPreview.value.visible = false
}

function keepThumb() { clearTimeout(thumbTimer) }



/* style */