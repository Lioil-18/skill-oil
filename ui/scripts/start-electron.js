// start-electron.js — wait for Vite, then launch Electron
// Called by concurrently in the "dev" npm script.
const { spawn } = require('child_process');
const path = require('path');

const VITE_URL = process.env.VITE_URL || 'http://127.0.0.1:5173';
const ROOT = path.resolve(__dirname, '..');

console.log('[start-electron] Waiting for Vite at', VITE_URL);

// Use wait-on as a library (not CLI) to avoid shell-operator issues on Windows
const waitOn = require('wait-on');
waitOn({
  resources: [VITE_URL],
  timeout: 60000,       // 60s timeout
  interval: 1000,       // poll every 1s
  validateStatus: (status) => status >= 200 && status < 400,
})
  .then(() => {
    console.log('[start-electron] Vite ready, launching Electron...');
    const electronPath = path.join(ROOT, 'node_modules', '.bin', 'electron.cmd');
    const proc = spawn(electronPath, ['.'], {
      cwd: ROOT,
      stdio: 'inherit',
      shell: true,
      env: { ...process.env, VITE_URL },
    });
    proc.on('exit', (code) => {
      console.log('[start-electron] Electron exited with code', code);
      process.exit(code);
    });
  })
  .catch((err) => {
    console.error('[start-electron] Failed:', err.message);
    process.exit(1);
  });
