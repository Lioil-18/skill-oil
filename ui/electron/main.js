/**
 * Electron main process — Video Batch Toolkit UI v2
 */
const { app, BrowserWindow, ipcMain, shell, dialog } = require('electron')
const path = require('path')
const fs = require('fs')
const os = require('os')
const net = require('net')
const { spawn } = require('child_process')

let mainWindow = null
let apiProcess = null
let actualApiPort = 5000  // dynamically assigned after port negotiation
let _apiShuttingDown = false
let _apiRestartCount = 0
const _API_MAX_RESTARTS = 5
const isDev = !app.isPackaged
// In dev: __dirname/../.. = video-batch-toolkit/
// In packaged: process.resourcesPath = resources/
const PROJECT_ROOT = isDev ? path.join(__dirname, '..', '..') : process.resourcesPath
const DIST_INDEX = path.join(__dirname, '..', 'dist', 'index.html')
const VITE_URL = 'http://localhost:5173'

function getUserDataDir() {
  // Same logic as src/lib/db.py get_user_data_dir()
  if (process.env.VBT_DATA_DIR) return process.env.VBT_DATA_DIR
  if (process.platform === 'win32') {
    const appdata = process.env.APPDATA || path.join(os.homedir(), 'AppData', 'Roaming')
    return path.join(appdata, 'VideoBatchToolkit')
  } else if (process.platform === 'darwin') {
    return path.join(os.homedir(), 'Library', 'Application Support', 'VideoBatchToolkit')
  } else {
    const xdg = process.env.XDG_DATA_HOME || path.join(os.homedir(), '.local', 'share')
    return path.join(xdg, 'VideoBatchToolkit')
  }
}

function getOutputDir() {
  if (process.env.VBT_OUTPUT_DIR) return process.env.VBT_OUTPUT_DIR
  return path.join(os.homedir(), 'Desktop', 'VBT_Output')
}

function findPython() {
  // Priority: bundled portable Python > tools > system PATH
  const candidates = [
    path.join(PROJECT_ROOT, 'tools', 'python', 'python.exe'),
    path.join(PROJECT_ROOT, 'tools', 'python', 'python3.exe'),
  ]
  for (const c of candidates) {
    if (fs.existsSync(c)) { console.log('[PY] Using bundled:', c); return c }
  }
  // Try system PATH
  try {
    const r = require('child_process').execSync('where python 2>nul', { encoding: 'utf8', timeout: 5000 }).trim()
    if (r) {
      const py = r.split('\n')[0].replace(/\r/g, '')
      // Verify it actually runs
      require('child_process').execSync('"' + py + '" --version', { encoding: 'utf8', timeout: 3000 })
      console.log('[PY] Using system:', py)
      return py
    }
  } catch {}
  try {
    const r = require('child_process').execSync('where python3 2>nul', { encoding: 'utf8', timeout: 5000 }).trim()
    if (r) {
      const py = r.split('\n')[0].replace(/\r/g, '')
      require('child_process').execSync('"' + py + '" --version', { encoding: 'utf8', timeout: 3000 })
      console.log('[PY] Using system:', py)
      return py
    }
  } catch {}
  return null // Python not found — caller must handle gracefully
}

function getApiPort() {
  return actualApiPort
}

// ── Port auto-detection (Node net module, no external deps) ──

function isPortOccupied(port) {
  return new Promise((resolve) => {
    const server = net.createServer()
    server.unref()
    server.on('error', () => resolve(true))
    server.listen(port, '127.0.0.1', () => {
      server.close(() => resolve(false))
    })
  })
}

async function getAvailablePort(startPort = 5000, maxPort = 5100) {
  for (let port = startPort; port <= maxPort; port++) {
    const occupied = await isPortOccupied(port)
    if (!occupied) {
      console.log('[API] Port ' + port + ' is free — selecting')
      return port
    }
  }
  console.error('[API] All ports ' + startPort + '-' + maxPort + ' are occupied')
  return -1
}

// ── Port lock & process guard ─────────────────────────────────
function getPidFilePath() {
  return path.join(getUserDataDir(), '.vbt_api.pid')
}

function writePidFile(pid) {
  try { fs.writeFileSync(getPidFilePath(), String(pid), 'utf8') } catch {}
}

function readPidFile() {
  try { return parseInt(fs.readFileSync(getPidFilePath(), 'utf8'), 10) } catch { return null }
}

function removePidFile() {
  try { if (fs.existsSync(getPidFilePath())) fs.unlinkSync(getPidFilePath()) } catch {}
}

function checkPortInUse(port) {
  try {
    require('child_process').execSync(
      `netstat -ano | findstr ":${port} " | findstr "LISTENING"`,
      { encoding: 'utf8', timeout: 3000 }
    )
    return true
  } catch { return false }
}

function killApiProcess() {
  if (!apiProcess) return
  _apiShuttingDown = true
  console.log('[API] Terminating backend process (PID:' + apiProcess.pid + ')...')
  try { apiProcess.kill() } catch {}
  apiProcess = null
  removePidFile()
}

function assertPortFree(port) {
  // Step 1: kill our managed process if alive
  killApiProcess()

  // Step 2: check PID file for zombie from previous crash
  const stalePid = readPidFile()
  if (stalePid) {
    console.warn('[API] Orphan PID file found (PID:' + stalePid + '), killing...')
    try { process.kill(stalePid) } catch {}
    removePidFile()
  }

  // Step 3: wait for port release
  if (checkPortInUse(port)) {
    // Port still busy — likely external process, wait 2s then retry
    console.warn('[API] Port ' + port + ' occupied, waiting for release...')
    try {
      require('child_process').execSync('timeout /t 2 /nobreak >nul', { timeout: 5000 })
    } catch {}
    if (checkPortInUse(port)) {
      console.error('[API] Port ' + port + ' still occupied by external process — giving up')
      return false
    }
  }
  return true
}

async function restartApiServer() {
  console.log('[API] Restarting API server...')
  killApiProcess()
  // Wait briefly for port release then restart
  await new Promise(r => setTimeout(r, 1000))
  const ok = await startApiServer()
  if (!ok) {
    console.error('[API] Failed to restart API server')
  }
}

async function startApiServer() {
  // ── Read port range from user config (api.port_range_start / api.port_range_end) ──
  let portStart = 5000, portEnd = 5100
  try {
    const cfgPath = path.join(getUserDataDir(), 'user_config.json')
    if (fs.existsSync(cfgPath)) {
      const cfg = JSON.parse(fs.readFileSync(cfgPath, 'utf8'))
      if (cfg && cfg.api) {
        if (typeof cfg.api.port_range_start === 'number') portStart = cfg.api.port_range_start
        if (typeof cfg.api.port_range_end === 'number') portEnd = cfg.api.port_range_end
        console.log('[API] Port range from config: ' + portStart + '-' + portEnd)
      }
    }
  } catch {}

  const port = await getAvailablePort(portStart, portEnd)
  if (port === -1) {
    console.error('[API] All ports 5000-5100 occupied — cannot start backend')
    return false
  }
  actualApiPort = port
  const apiPort = String(port)
  console.log('[API] Starting backend on port ' + apiPort)

  // Packaged: use PyInstaller-built api_server.exe from backend/
  const exePath = path.join(PROJECT_ROOT, 'backend', 'api_server', 'api_server.exe')
  if (fs.existsSync(exePath)) {
    console.log('[API] Using PyInstaller bundle:', exePath)
    const ffmpegBin = path.join(PROJECT_ROOT, 'tools', 'ffmpeg', 'bin')
    const envPatch = { ...process.env, VBT_DATA_DIR: getUserDataDir(), VBT_OUTPUT_DIR: getOutputDir() }
    if (fs.existsSync(ffmpegBin)) {
      envPatch.PATH = ffmpegBin + path.delimiter + (process.env.PATH || '')
    }
    try {
      apiProcess = spawn(exePath, ['--port', apiPort], {
        cwd: PROJECT_ROOT,
        stdio: 'pipe',
        env: envPatch,
      })
      writePidFile(apiProcess.pid)
      apiProcess.on('error', (e) => console.warn('[API] spawn error:', e.message))
      apiProcess.stderr.on('data', (d) => console.error('[API]', d.toString()))
      apiProcess.on('close', (code) => {
        console.log('[API] exited:', code)
        removePidFile()
      })
      return true
    } catch (e) {
      console.warn('API server start failed:', e.message)
      return false
    }
  }

  // Dev: start via Python interpreter
  const pythonPath = findPython()
  if (!pythonPath) {
    console.error('[API] Python not found — cannot start API server')
    return false
  }
  const pythonScript = path.join(PROJECT_ROOT, 'src', 'api_server.py')
  // apiPort already defined in outer scope
  const ffmpegBin = path.join(PROJECT_ROOT, 'tools', 'ffmpeg', 'bin')
  const envPatch = { ...process.env, PYTHONUNBUFFERED: '1', VBT_DATA_DIR: getUserDataDir(), VBT_OUTPUT_DIR: getOutputDir() }

  // Locate nvidia CUDA runtime DLL directories for PyTorch
  try {
    const sitePackages = require('child_process').execSync(
      `"${pythonPath}" -c "import site; print(site.getsitepackages()[0])"`,
      { encoding: 'utf8', timeout: 5000 }
    ).trim()
    if (sitePackages && fs.existsSync(sitePackages)) {
      const nvidiaDirs = fs.readdirSync(sitePackages, { withFileTypes: true })
        .filter(d => d.isDirectory() && d.name.startsWith('nvidia_'))
        .map(d => path.join(sitePackages, d.name))
      for (const nd of nvidiaDirs) {
        const binDir = path.join(nd, 'bin')
        if (fs.existsSync(binDir)) {
          envPatch.PATH = binDir + path.delimiter + (envPatch.PATH || '')
        }
      }
      // Also add torch lib
      const torchLib = path.join(sitePackages, 'torch', 'lib')
      if (fs.existsSync(torchLib)) {
        envPatch.PATH = torchLib + path.delimiter + (envPatch.PATH || '')
      }
    }
  } catch (e) {
    console.warn('[CUDA] Could not detect CUDA DLL paths:', e.message)
  }

  if (fs.existsSync(ffmpegBin)) {
    envPatch.PATH = ffmpegBin + path.delimiter + (envPatch.PATH || '')
  }
  try {
    apiProcess = spawn(pythonPath, [pythonScript, '--port', apiPort], {
      cwd: path.join(PROJECT_ROOT, 'src'),
      stdio: 'pipe',
      env: envPatch,
    })
    writePidFile(apiProcess.pid)
    apiProcess.on('error', (e) => console.warn('[API] spawn error:', e.message))
    apiProcess.stderr.on('data', (d) => console.error('[API]', d.toString()))
    apiProcess.on('close', (code) => {
      console.log('[API] exited:', code)
      removePidFile()
      // P1-01: auto-restart on unexpected exit
      if (_apiShuttingDown) {
        _apiShuttingDown = false
        _apiRestartCount = 0
        return
      }
      if (_apiRestartCount < _API_MAX_RESTARTS) {
        _apiRestartCount++
        const delay = Math.min(2000 * _apiRestartCount, 30000)
        console.log(`[API] Auto-restart in ${delay/1000}s (attempt ${_apiRestartCount}/${_API_MAX_RESTARTS})`)
        setTimeout(() => {
          if (mainWindow) mainWindow.webContents.send('api-restarting', { attempt: _apiRestartCount })
          startApiServer()
        }, delay)
      } else {
        console.error(`[API] Max restarts (${_API_MAX_RESTARTS}) exceeded — giving up`)
        if (mainWindow) mainWindow.webContents.send('api-dead', {})
        _apiRestartCount = 0
      }
    })
    return true
  } catch (e) {
    console.warn('API server start failed:', e.message)
    return false
  }
}

async function createWindow() {
  const apiReady = await waitForApi(20000)

  if (!apiReady) {
    // API server failed to start — diagnose and show error
    const { dialog, shell } = require('electron')
    const port = getApiPort()
    let detail = ''

    // Check 1: is the exe present?
    const exePath = path.join(PROJECT_ROOT, 'backend', 'api_server', 'api_server.exe')
    if (!fs.existsSync(exePath)) {
      detail += '\n- api_server.exe not found at:\n  ' + exePath
    }

    // Check 2: VC++ Redist
    let vcInstalled = false
    try {
      const regPath = 'HKLM\\SOFTWARE\\Microsoft\\VisualStudio\\14.0\\VC\\Runtimes\\x64'
      const result = require('child_process').execSync(
        `reg query "${regPath}" /v Installed 2>nul`, { encoding: 'utf8', timeout: 3000 }
      )
      if (result.includes('0x1')) vcInstalled = true
    } catch {}
    if (!vcInstalled) {
      detail += '\n- Visual C++ Redistributable 2015-2022 missing (required for Python backend)'
      detail += '\n  Download: https://aka.ms/vs/17/release/vc_redist.x64.exe'
    }

    // Check 3: port in use
    try {
      require('child_process').execSync(`netstat -ano | findstr :${port}`, { encoding: 'utf8', timeout: 3000 })
      detail += `\n- Port ${port} appears to be in use`
    } catch {}

    const buttons = vcInstalled ? ['OK'] : ['Download VC++ Redist', 'OK']
    const choice = dialog.showMessageBoxSync({
      type: 'error',
      title: 'Backend failed to start',
      message: `Video Batch Toolkit backend could not start on port ${port}.`,
      detail: 'Possible causes:' + (detail || '\n- Unknown error (check logs)'),
      buttons: buttons,
      defaultId: 0,
    })

    if (!vcInstalled && choice === 0) {
      shell.openExternal('https://aka.ms/vs/17/release/vc_redist.x64.exe')
    }

    app.quit()
    return
  }

  // ── GPU / Rendering configuration ──────────────────────────
  // Read GPU acceleration toggle from backend config
  let gpuAccel = false  // default: off (CPU-safe)
  try {
    const http = require('http')
    const resp = await new Promise((resolve, reject) => {
      const req = http.get(`${API_BASE}/api/config`, (res) => {
        let body = ''
        res.on('data', d => body += d)
        res.on('end', () => { try { resolve(JSON.parse(body)) } catch { resolve({}) } })
      })
      req.on('error', () => resolve({}))
      req.setTimeout(2000, () => { req.destroy(); resolve({}) })
    })
    gpuAccel = !!(resp?.gpu?.acceleration_enabled)
  } catch {}

  const browserOpts = {
    width: 1280, height: 800, minWidth: 960, minHeight: 640,
    title: 'Video Batch Toolkit',
    autoHideMenuBar: true,
    backgroundColor: '#1a1a2e',
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
    },
  }

  // GPU acceleration control via Chromium command-line flags
  if (!gpuAccel) {
    app.commandLine.appendSwitch('disable-gpu')
    app.commandLine.appendSwitch('disable-gpu-compositing')
    console.log('[GPU] Hardware acceleration DISABLED (software rendering)')
  } else {
    app.commandLine.appendSwitch('enable-gpu-rasterization')
    app.commandLine.appendSwitch('enable-zero-copy')
    console.log('[GPU] Hardware acceleration ENABLED')
  }

  mainWindow = new BrowserWindow(browserOpts)

  // GPU process crash detection → auto-fallback to software
  mainWindow.webContents.on('gpu-crashed', (event, killed) => {
    console.warn('[GPU] GPU process crashed, disabling hardware acceleration')
    app.commandLine.appendSwitch('disable-gpu')
    app.commandLine.appendSwitch('disable-gpu-compositing')
    // Notify frontend
    try { mainWindow.webContents.send('gpu-status-changed', { available: false, reason: 'crash' }) } catch {}
  })

  // P2-9: Restore saved window position
  try {
    const statePath = path.join(app.getPath('userData'), 'window-state.json')
    if (fs.existsSync(statePath)) {
      const bounds = JSON.parse(fs.readFileSync(statePath, 'utf8'))
      if (bounds && typeof bounds.x === 'number') {
        mainWindow.setBounds(bounds)
      }
    }
  } catch {} // ignore corrupt state

  let loaded = false

  // Try Vite dev server first (dev mode only)
  if (isDev) {
    const viteOk = await isViteRunning()
    if (viteOk) {
      try {
        await mainWindow.loadURL(VITE_URL)
        mainWindow.webContents.openDevTools()
        loaded = true
        console.log('[VBT] Loaded via Vite dev server')
      } catch (e) {
        console.error('[VBT] Vite loadURL failed:', e.message)
      }
    }
  }

  // Fallback: load dist build
  if (!loaded && fs.existsSync(DIST_INDEX)) {
    try {
      await mainWindow.loadFile(DIST_INDEX)
      loaded = true
      console.log('[VBT] Loaded via dist/index.html')
    } catch (e) {
      console.error('[VBT] dist loadFile failed:', e.message)
    }
  }

  // Last resort: error page
  if (!loaded) {
    const errorHtml = '<html><body style="font-family:sans-serif;padding:40px"><h2>VBT \u542f\u52a8\u5931\u8d25</h2><p>Vite dev server \u4e0d\u53ef\u7528\uff0c\u4e14\u672a\u627e\u5230 dist/index.html\u3002</p><p>\u8bf7\u8fd0\u884c <code>npm run build</code> \u6784\u5efa\u524d\u7aef\uff0c\u6216\u8fd0\u884c <code>npm run dev</code> \u542f\u52a8\u5f00\u53d1\u670d\u52a1\u5668\u3002</p></body></html>'
    await mainWindow.loadURL('data:text/html;charset=utf-8,' + encodeURIComponent(errorHtml))
  }

  // Save window state on close
mainWindow.on('closed', () => {
  try {
    const bounds = mainWindow?.getBounds()
    if (bounds) require('fs').writeFileSync(
      require('path').join(app.getPath('userData'), 'window-state.json'),
      JSON.stringify(bounds), 'utf8'
    )
  } catch {}
  mainWindow = null
})
}

const API_BASE = 'http://127.0.0.1:' + getApiPort()

async function waitForApi(maxWait = 15000) {
  const deadline = Date.now() + maxWait
  while (Date.now() < deadline) {
    try { const r = await fetch(`${API_BASE}/api/health`); if (r.ok) return true } catch {}
    await new Promise(r => setTimeout(r, 300))
  }
  return false
}

async function isViteRunning() {
  return new Promise((resolve) => {
    const http = require('http')
    const req = http.get(`${VITE_URL}/`, (res) => {
      resolve(res.statusCode === 200 || res.statusCode === 304)
    })
    req.on('error', () => resolve(false))
    req.setTimeout(2000, () => { req.destroy(); resolve(false) })
  })
}

async function apiFetch(method, path, body, timeoutMs = 30000) {
  const _start = Date.now()
  try {
    const opts = { method, headers: { 'Content-Type': 'application/json' } }
    if (body) opts.body = JSON.stringify(body)
    if (timeoutMs > 0) opts.signal = AbortSignal.timeout(timeoutMs)
    const resp = await fetch(`${API_BASE}${path}`, opts)
    const data = await resp.json()
    // X-1: normalize errors to {code, msg, detail} shape (backward-compat with legacy flat errors)
    if (data && !data.ok && !resp.ok) {
      if (!data.error || typeof data.error === 'string') {
        data.error = { code: data.error || 'UNKNOWN', msg: data.stderr || data.error || `HTTP ${resp.status}` }
      }
      if (!data.error.detail && data.stderr && data.stderr !== data.error.msg) {
        data.error.detail = data.stderr
      }
    }
    return { ok: resp.ok, status: resp.status, elapsed: Date.now() - _start, ...data }
  } catch (err) {
    // Distinguish timeout from network errors
    const isTimeout = err.name === 'TimeoutError' || err.name === 'AbortError'
    if (isTimeout) {
      console.warn(`[API] TIMEOUT ${method} ${path} (${timeoutMs}ms)`)
      return { ok: false, status: 0, elapsed: Date.now() - _start, error: { code: 'TIMEOUT', msg: `接口请求超时 (${timeoutMs / 1000}s)` } }
    }
    console.warn(`[API] NETWORK-ERR ${method} ${path}:`, err.message)
    return { ok: false, status: 0, elapsed: Date.now() - _start, error: { code: 'NETWORK', msg: `无法连接后端服务 (端口: ${getApiPort()})` }, _suggest: '请确认 Video Batch Toolkit 后端是否已启动' }
  }
}

function normLlm(c = {}) {
  return { api_key: c.apiKey || c.api_key || '', api_base: c.apiBase || c.api_base || 'https://api.openai.com/v1', model: c.model || 'gpt-4o' }
}

// --- API handlers ---
ipcMain.handle('api:health',       () => apiFetch('GET', '/api/health'))
ipcMain.handle('api:environment',  () => apiFetch('GET', '/api/environment'))
ipcMain.handle('api:merge-all',    (_, o) => apiFetch('POST', '/api/merge-all', o, 0))
ipcMain.handle('api:job-status',   (_, id) => apiFetch('GET', `/api/jobs/${id}`))
ipcMain.handle('api:list-files',   (_, o) => apiFetch('POST', '/api/list-files', o))
ipcMain.handle('api:extract-subtitles', (_, v, d) => apiFetch('POST', '/api/extract-subtitles', { video: v, diarize: d }))
ipcMain.handle('api:llm-optimize', (_, t, s, c) => apiFetch('POST', '/api/llm/optimize', { transcript: t, style: s, ...normLlm(c) }))
ipcMain.handle('api:llm-summarize',(_, t, tp, c) => apiFetch('POST', '/api/llm/summarize', { transcript: t, topic: tp, ...normLlm(c) }))
ipcMain.handle('api:llm-sort',     (_, f, c) => apiFetch('POST', '/api/llm/sort', { files: f, ...normLlm(c) }, 0))
ipcMain.handle('api:llm-test',     (_, c) => apiFetch('POST', '/api/llm/test', normLlm(c)))
ipcMain.handle('api:whisper-models',   () => apiFetch('GET', '/api/whisper/models'))
ipcMain.handle('api:whisper-switch',   (_, m) => apiFetch('POST', '/api/whisper/switch', { model: m }))
ipcMain.handle('api:whisper-download', (_, m) => apiFetch('POST', '/api/whisper/download/' + encodeURIComponent(m)))
ipcMain.handle('api:whisper-delete',   (_, m) => apiFetch('DELETE', '/api/whisper/models/' + encodeURIComponent(m)))
ipcMain.handle('api:whisper-progress', () => apiFetch('GET', '/api/whisper/progress'))
ipcMain.handle('api:records',          () => apiFetch('GET', '/api/records'))
ipcMain.handle('api:records-refresh',  () => apiFetch('POST', '/api/records/refresh'))
ipcMain.handle('api:records-clear',    () => apiFetch('POST', '/api/records/clear'))
ipcMain.handle('api:relations',      (_, params) => apiFetch('GET', '/api/relations?' + new URLSearchParams(params || {}).toString()))
ipcMain.handle('api:video-meta',       (_e, o) => apiFetch('POST', '/api/video-meta', o || {}))
ipcMain.handle('api:abort-job',       (_e, id) => apiFetch('POST', `/api/jobs/${id}/abort`))
ipcMain.handle('api:cuda-status',      () => apiFetch('GET', '/api/cuda/status'))
ipcMain.handle('api:cuda-switch',      (_, d) => apiFetch('POST', '/api/cuda/switch', { device: d }))
ipcMain.handle('api:cuda-detect',      () => apiFetch('POST', '/api/cuda/detect'))
ipcMain.handle('api:hw-encoders',    () => apiFetch('GET', '/api/hw/encoders'))
ipcMain.handle('api:env-check',         () => apiFetch('GET', '/api/env/check'))
ipcMain.handle('api:env-install-ffmpeg', () => apiFetch('POST', '/api/env/install-ffmpeg', null, 300000))
ipcMain.handle('api:env-install-python',  () => apiFetch('POST', '/api/env/install-python', null, 900000))
ipcMain.handle('api:env-install-node',    () => apiFetch('POST', '/api/env/install-node', null, 900000))
ipcMain.handle('api:env-install-vc-redist', () => apiFetch('POST', '/api/env/install-vc-redist', null, 900000))
ipcMain.handle('api:ffmpeg-detail',   () => apiFetch('GET', '/api/ffmpeg/detail'))
ipcMain.handle('api:extract-audio',    (_, o) => apiFetch('POST', '/api/extract-audio', o, 0))
ipcMain.handle('api:transcribe-text',  (_, o) => apiFetch('POST', '/api/transcribe-text', o, 0))
ipcMain.handle('api:save-record',      (_, o) => apiFetch('POST', '/api/records', o))
ipcMain.handle('api:check-video-specs',  (_, o) => apiFetch('POST', '/api/check-video-specs', o, 0))
ipcMain.handle('api:detect-duplicates', (_, o) => apiFetch('POST', '/api/detect-duplicates', o, 0))
ipcMain.handle('api:compute-hashes',    (_, o) => apiFetch('POST', '/api/compute-hashes', o, 0))
ipcMain.handle('api:file-hash',         (_, p) => apiFetch('GET',  '/api/file-hash/' + encodeURIComponent(p)))

// --- Meta Bindings ---
ipcMain.handle('api:meta-bind',        (_, o) => apiFetch('POST', '/api/meta/bind', o, 0))
ipcMain.handle('api:meta-by-hash',    (_, h) => apiFetch('GET', '/api/meta/by-hash/' + encodeURIComponent(h)))
ipcMain.handle('api:meta-by-file',   (_, p) => apiFetch('GET', '/api/meta/by-file/' + encodeURIComponent(p)))
ipcMain.handle('api:meta-unbind',    (_, o) => apiFetch('DELETE', '/api/meta/unbind', o, 0))
ipcMain.handle('api:thumbnail-preview', async (_, p) => {
  const file = typeof p === 'string' ? p : (p?.file || p?.path || '')
  const sz = (typeof p === 'object' && p?.size) || 'small'
  const r = await apiFetch('GET', '/api/thumbnail?path=' + encodeURIComponent(file) + '&size=' + encodeURIComponent(sz))
  if (!r?.ok || !r?.path) return { ok: false, error: r?.error || 'unknown' }
  try {
    const buf = fs.readFileSync(r.path)
    return { ok: true, base64: 'data:image/jpeg;base64,' + buf.toString('base64'), cached: r.cached }
  } catch (e) { return { ok: false, error: e.message } }
})

// --- New: Config & Env handlers ---
ipcMain.handle('api:config-get',       () => apiFetch('GET', '/api/config'))
ipcMain.handle('api:config-update',    (_, d) => apiFetch('POST', '/api/config', d))
ipcMain.handle('api:config-test-hf',   (_, d) => apiFetch('POST', '/api/config/test-hf', d))
ipcMain.handle('api:config-test-hf-stored', () => apiFetch('POST', '/api/config/test-hf-stored', {}))
ipcMain.handle('api:pyannote-status',   () => apiFetch('GET', '/api/pyannote/status'))
ipcMain.handle('api:pyannote-install',  () => apiFetch('POST', '/api/pyannote/install'))
ipcMain.handle('api:pyannote-uninstall',() => apiFetch('POST', '/api/pyannote/uninstall'))
ipcMain.handle('api:pyannote-update',   () => apiFetch('POST', '/api/pyannote/update'))
ipcMain.handle('api:pyannote-clear-cache', () => apiFetch('POST', '/api/pyannote/clear-cache'))
ipcMain.handle('api:pyannote-progress', (_, job_id) => {
  const path = job_id ? `/api/pyannote/progress?job_id=${encodeURIComponent(job_id)}` : '/api/pyannote/progress'
  return apiFetch('GET', path)
})
ipcMain.handle('api:pyannote-cancel',  (_, job_id) => {
  const path = job_id ? `/api/pyannote/cancel?job_id=${encodeURIComponent(job_id)}` : '/api/pyannote/cancel'
  return apiFetch('POST', path)
})
ipcMain.handle('api:pyannote-download-model', () => apiFetch('POST', '/api/pyannote/download-model'))
ipcMain.handle('api:pyannote-download-model-progress', (_, job_id) => {
  const path = job_id ? `/api/pyannote/download-model/progress?job_id=${encodeURIComponent(job_id)}` : '/api/pyannote/download-model/progress'
  return apiFetch('GET', path)
})
ipcMain.handle('api:whisper-cache-path',() => apiFetch('GET', '/api/whisper/cache-path'))

// --- Window control handlers ---
ipcMain.handle('window:new-window', () => {
  createWindow().catch(console.error)
  return { ok: true }
})
ipcMain.handle('window:reload', () => {
  if (mainWindow) mainWindow.webContents.reload()
  return { ok: true }
})
ipcMain.handle('window:force-reload', () => {
  if (mainWindow) mainWindow.webContents.reloadIgnoringCache()
  return { ok: true }
})
ipcMain.handle('window:open-dev-tools', () => {
  if (mainWindow) mainWindow.webContents.openDevTools()
  return { ok: true }
})
ipcMain.handle('api:restart-server', async () => {
  await restartApiServer()
  return { ok: true, port: actualApiPort }
})
ipcMain.handle('api:port', () => actualApiPort)

ipcMain.handle('shell:openExternal', (_, u) => shell.openExternal(u))
ipcMain.handle('shell:openPath', (_, p) => shell.openPath(p))
ipcMain.handle('shell:showItemInFolder', (_, p) => shell.showItemInFolder(p))
ipcMain.handle('fs:fileExists', (_, p) => { try { return fs.existsSync(p) } catch { return false } })
ipcMain.handle('fs:stat', (_, p) => { try { const s = fs.statSync(p); return { exists: true, size: s.size } } catch { return { exists: false } } })

ipcMain.handle('dialog:select-video-files', async () => {
  const r = await dialog.showOpenDialog(mainWindow, {
    title: '\u9009\u62e9\u89c6\u9891\u6587\u4ef6',
    properties: ['openFile', 'multiSelections'],
    filters: [{ name: '\u89c6\u9891\u6587\u4ef6', extensions: ['mp4','mov','avi','mkv','webm','flv','wmv','m4v','ts'] }],
  })
  return r.canceled ? { canceled: true, files: [] } : { canceled: false, files: r.filePaths }
})
ipcMain.handle('dialog:select-folder', async () => {
  const r = await dialog.showOpenDialog(mainWindow, {
    title: '\u9009\u62e9\u89c6\u9891\u6587\u4ef6\u5939',
    properties: ['openDirectory'],
  })
  return r.canceled ? { canceled: true, path: '' } : { canceled: false, path: r.filePaths[0] }
})
ipcMain.handle('dialog:select-file', async (_event, opts) => {
  const r = await dialog.showOpenDialog(mainWindow, {
    title: opts?.title || '\u9009\u62e9\u6587\u4ef6',
    properties: ['openFile'],
    filters: opts?.filters || [{ name: '\u6240\u6709\u6587\u4ef6', extensions: ['*'] }],
  })
  return r.canceled ? { canceled: true, path: '' } : { canceled: false, path: r.filePaths[0] }
})

app.whenReady().then(async () => {
  const started = await startApiServer()
  if (!started) {
    const { dialog } = require('electron')
    dialog.showErrorBox('后端启动失败', `无法在端口范围 5000-5100 内找到可用端口启动后端服务。
请关闭占用端口的其他程序后重试。`)
    app.quit()
    return
  }
  setTimeout(createWindow, 300)
})

app.on('before-quit', () => {
  console.log('[APP] Quitting — cleaning up backend...')
  killApiProcess()
})

app.on('window-all-closed', () => {
  killApiProcess()
  if (process.platform !== 'darwin') app.quit()
})

app.on('activate', () => { if (!mainWindow) createWindow() })
