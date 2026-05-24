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
  const aborting = ref(false)
  let _pollTimer = null
  const showLog = ref(true)
  const logs = ref(_loadLogs())

  // ── Env Cache (M1: silent check optimization) ──
  const envCache = ref(null)        // { items, timestamp } or null
  const envCacheTTL = 5 * 60 * 1000 // 5 minutes
  const moduleSummariesCache = ref({}) // { whisper, ffmpeg, llm, hftoken, pyannote }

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
    // Priority 1: Load from backend user_config.json
    loadConfigFromBackend()
    // Priority 2: Fallback to localStorage (backward compat)
    try {
      const saved = localStorage.getItem(STORAGE_KEY)
      if (!saved) return
      const cfg = JSON.parse(saved)
      // Only apply localStorage fallback if backend didn't provide values
      if (!llmConfig.value.apiKey && cfg.apiKey) llmConfig.value.apiKey = cfg.apiKey
      if (!llmConfig.value.provider && cfg.provider) llmConfig.value.provider = cfg.provider
      if (!llmConfig.value.model && cfg.model) llmConfig.value.model = cfg.model
      if (!llmConfig.value.apiBase && cfg.apiBase) llmConfig.value.apiBase = cfg.apiBase
      if (cfg.llmEnabled !== undefined && llmEnabled.value === true) llmEnabled.value = cfg.llmEnabled
    } catch { /* ignore corrupt data */ }
    // After migrating, save to backend and clear localStorage
    if (llmConfig.value.apiKey) { saveConfigToBackend(); clearLocalStorageConfig() }
  }

  // ── Backend Config API ──────────────────────────────────────────
  const userConfig = ref(null)
  const configLoaded = ref(false)

  async function loadConfigFromBackend() {
    try {
      const r = await window.vbt?.api?.configGet?.()
      if (r?.ok && r.config) {
        userConfig.value = r.config
        configLoaded.value = true
        // Sync LLM section
        if (r.config.llm) {
          if (r.config.llm.provider) llmConfig.value.provider = r.config.llm.provider
          if (r.config.llm.model) llmConfig.value.model = r.config.llm.model
          if (r.config.llm.api_base) llmConfig.value.apiBase = r.config.llm.api_base
          // apiKey may be masked '***', only set if we don't already have it
          if (r.config.llm.api_key && !r.config.llm.api_key.includes('***')) {
            llmConfig.value.apiKey = r.config.llm.api_key
          }
        }
      }
    } catch { /* backend unavailable, use localStorage fallback */ }
  }

  async function saveConfigToBackend() {
    try {
      await window.vbt?.api?.configUpdate?.({
        llm: {
          provider: llmConfig.value.provider,
          model: llmConfig.value.model,
          api_base: llmConfig.value.apiBase,
          api_key: llmConfig.value.apiKey,
        }
      })
    } catch { /* backend save failed, localStorage is fallback */ }
  }

  async function saveSubtitleConfig(hfToken) {
    try {
      const r = await window.vbt?.api?.configUpdate?.({ subtitle: { hf_token: hfToken } })
      let err = r?.error
      if (err && typeof err !== 'string') err = err.message || JSON.stringify(err)
      return { ok: r?.ok || false, error: err || null }
    } catch (e) { return { ok: false, error: e.message || '网络异常，请重试' } }
  }

  async function testHfToken(token) {
    try {
      const r = await window.vbt?.api?.configTestHf?.({ token })
      return r
    } catch (e) { return { ok: false, error: e.message } }
  }

  async function testStoredHfToken() {
    try {
      const r = await window.vbt?.api?.configTestHfStored?.()
      return r
    } catch (e) { return { ok: false, error: e.message } }
  }

  async function getPyannoteStatus() {
    try {
      const r = await window.vbt?.api?.pyannoteStatus?.()
      return r
    } catch (e) { return { ok: false, installed: false, error: e.message } }
  }

  async function installPyannote() {
    try {
      const r = await window.vbt?.api?.pyannoteInstall?.()
      return r
    } catch (e) { return { ok: false, error: e.message } }
  }

  async function updatePyannote() {
    try {
      const r = await window.vbt?.api?.pyannoteUpdate?.()
      return r
    } catch (e) { return { ok: false, error: e.message } }
  }

  async function clearPyannoteCache() {
    try {
      const r = await window.vbt?.api?.pyannoteClearCache?.()
      return r
    } catch (e) { return { ok: false, error: e.message } }
  }

  async function pollPyannoteProgress(jobId) {
    try {
      const r = await window.vbt?.api?.pyannoteProgress?.(jobId)
      return r
    } catch (e) { return { ok: false, error: e.message } }
  }

  async function cancelPyannote(jobId) {
    try {
      const r = await window.vbt?.api?.pyannoteCancel?.(jobId)
      return r
    } catch (e) { return { ok: false, error: e.message } }
  }

  async function downloadPyannoteModel() {
    try {
      const r = await window.vbt?.api?.pyannoteDownloadModel?.()
      return r
    } catch (e) { return { ok: false, error: e.message } }
  }
  async function pollDownloadModelProgress(jobId) {
    try {
      const r = await window.vbt?.api?.pyannoteDownloadModelProgress?.(jobId)
      return r
    } catch (e) { return { ok: false, error: e.message } }
  }

  async function getWhisperCachePath() {
    try {
      const r = await window.vbt?.api?.whisperCachePath?.()
      return r?.path || null
    } catch { return null }
  }

  function clearLocalStorageConfig() {
    try { localStorage.removeItem(STORAGE_KEY) } catch {}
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
    // Also save to backend user_config.json
    saveConfigToBackend()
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

  // ── Welcome Wizard ──
  const showWelcomeWizard = ref(false)

  async function checkFirstRun() {
    // First ensure config is loaded
    if (!configLoaded.value) await loadConfigFromBackend()
    const cfg = userConfig.value || {}
    // If wizard_seen is set, skip
    if (cfg.wizard_seen) return false
    // Check if any whisper model is downloaded
    try {
      const r = await window.vbt?.api?.whisperModels?.()
      const hasModel = r?.ok && r?.models?.some(m => m.is_downloaded || m.is_builtin)
      if (hasModel) return false
    } catch { /* can't reach backend, show wizard */ }
    // First run: no models, no wizard_seen
    showWelcomeWizard.value = true
    return true
  }

  function dismissWizard() {
    showWelcomeWizard.value = false
  }

  // ── M1: Silent Environment Check (startup + cache) ──
  async function silentEnvCheck() {
    // Don't run if cached and still fresh
    const now = Date.now()
    if (envCache.value && (now - envCache.value.timestamp) < envCacheTTL) return
    try {
      const envR = await window.vbt?.api?.envCheck?.()
      if (envR?.ok) {
        envCache.value = { items: envR.items || [], timestamp: now }
      }
    } catch { /* backend unavailable, keep stale cache if any */ }
    // Also refresh module summaries in parallel (best-effort)
    try {
      const [wr, fr, lr] = await Promise.allSettled([
        window.vbt?.api?.whisperModels?.(),
        window.vbt?.api?.ffmpegDetail?.(),
        window.vbt?.api?.configGet?.(),
      ])
      // Whisper summary
      if (wr.status === 'fulfilled' && wr.value?.ok) {
        const r = wr.value
        const downloaded = (r.models || []).filter(m => m.is_downloaded)
        const current = (r.models || []).find(m => m.is_current)
        if (current) {
          moduleSummariesCache.value.whisper = { status: 'ok', detail: `已安装 (${current.label || current.name})` }
        } else if (downloaded.length > 0) {
          moduleSummariesCache.value.whisper = { status: 'ok', detail: `${downloaded.length} 个已下载` }
        } else {
          moduleSummariesCache.value.whisper = { status: 'missing', detail: '未安装' }
        }
      }
      // FFmpeg summary
      if (fr.status === 'fulfilled' && fr.value?.ok) {
        const s = fr.value.overall
        if (s === 'ok') moduleSummariesCache.value.ffmpeg = { status: 'ok', detail: `正常 (v${fr.value.ffmpeg?.version || '?'})` }
        else if (s === 'outdated') moduleSummariesCache.value.ffmpeg = { status: 'outdated', detail: `版本低 (${fr.value.ffmpeg?.version || '?'})` }
        else moduleSummariesCache.value.ffmpeg = { status: 'missing', detail: '未安装' }
      }
      // LLM + HFToken summary (from config)
      if (lr.status === 'fulfilled' && lr.value?.ok) {
        const cfg = lr.value.config || {}
        const llm = cfg.llm || {}
        if (llm.provider && llm.model) {
          moduleSummariesCache.value.llm = { status: 'ok', detail: `${llm.provider} / ${llm.model}` }
        } else {
          moduleSummariesCache.value.llm = { status: 'missing', detail: '未配置' }
        }
        const token = cfg.subtitle?.hf_token || ''
        if (token && !token.includes('***')) {
          moduleSummariesCache.value.hftoken = { status: 'ok', detail: '已配置' }
        } else if (token) {
          moduleSummariesCache.value.hftoken = { status: 'ok', detail: '已配置 (已脱敏)' }
        } else {
          moduleSummariesCache.value.hftoken = { status: 'missing', detail: '未配置' }
        }
      }
      // Pyannote
      try {
        const pr = await window.vbt?.api?.pyannoteStatus?.()
        if (pr?.ok) {
          if (pr.installed) {
            moduleSummariesCache.value.pyannote = { status: 'ok', detail: '已安装' }
          } else {
            moduleSummariesCache.value.pyannote = { status: 'missing', detail: '未安装' }
          }
        }
      } catch { /* optional */ }
    } catch { /* best-effort summaries */ }
  }

  function invalidateEnvCache() {
    envCache.value = null
    moduleSummariesCache.value = {}
  }

  // ── Task Progress Polling (M4) ──
  function stopPolling() {
    if (_pollTimer !== null) { clearTimeout(_pollTimer); _pollTimer = null }
    aborting.value = false
  }

  async function pollJob(jobId, { onUpdate, onDone, onError } = {}) {
    stopPolling()
    const POLL_MS = 2000
    const DEADLINE = Date.now() + 3600_000
    async function tick() {
      if (Date.now() > DEADLINE) {
        processingJob.value = null
        onError?.(new Error('轮询超时'))
        return
      }
      try {
        const jr = await window.vbt?.api?.jobStatus?.(jobId)
        if (!jr) { _pollTimer = setTimeout(tick, POLL_MS); return }
        if (processingJob.value) {
          processingJob.value.stage = jr.step || jr.stage || '处理中...'
          processingJob.value.progress = jr.progress || 0
        }
        onUpdate?.(jr)
        if (jr.status !== 'running') {
          processingJob.value = null
          onDone?.(jr)
          return
        }
      } catch (e) { /* network glitch — retry */ }
      _pollTimer = setTimeout(tick, POLL_MS)
    }
    tick()
  }

  async function abortJob(jobId) {
    if (!jobId) return { ok: false, error: '无 jobId' }
    aborting.value = true
    try {
      const r = await window.vbt?.api?.abortJob?.(jobId)
      if (r?.ok) {
        processingJob.value = null
        addLog('任务已中止', 'info')
      } else {
        addLog(`中止失败: ${r?.error || '未知'}`, 'error')
      }
      return r
    } catch (e) {
      addLog(`中止异常: ${e.message}`, 'error')
      return { ok: false, error: e.message }
    } finally {
      aborting.value = false
    }
  }

  return {
    tabs, activeTab, showSettings,
    llmConfig, llmEnabled, promptTemplate,
    whisperModels, currentWhisperModel, whisperDownloading,
    processingJob, aborting, showLog, logs,
    envCache, moduleSummariesCache,
    providers, selectedProvider,
    userConfig, configLoaded, showWelcomeWizard,
    setLlmProvider, persistLlmConfig, clearLlmConfig,
    loadConfigFromBackend, saveConfigToBackend, checkFirstRun, dismissWizard,
    silentEnvCheck, invalidateEnvCache,
    saveSubtitleConfig, testHfToken, testStoredHfToken,
    getPyannoteStatus, installPyannote, updatePyannote,
    clearPyannoteCache, pollPyannoteProgress, cancelPyannote,
    downloadPyannoteModel, pollDownloadModelProgress,
    getWhisperCachePath,
    pollJob, stopPolling, abortJob,
    addLog, clearLogs,
  }
})