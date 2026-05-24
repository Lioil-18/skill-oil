// ── Shared UI utility functions ──

/** Pad a number to 2 digits: 3 → "03", 12 → "12" */
export function pad(n) { return String(n).padStart(2, '0') }

/** Extract filename from a full path. Works on both Windows and POSIX paths. */
export function fileName(p) {
  if (!p) return ''
  return p.split('\\').pop() || p.split('/').pop() || p
}

/** Extract lowercase file extension (without dot). */
export function fileExt(p) {
  if (!p) return ''
  return p.split('.').pop()?.toLowerCase() || ''
}

// ── Time formatting ──────────────────────────────────────────

/** Format a timestamp (ms) or ISO string to "YYYY-MM-DD HH:MM:SS" */
export function fmtTime(tsOrIso) {
  if (!tsOrIso) return ''
  try {
    const d = new Date(tsOrIso)
    if (isNaN(d.getTime())) return String(tsOrIso)
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
  } catch { return String(tsOrIso) }
}

/** Format an ISO string to "YYYY-MM-DD HH:MM" (no seconds) */
export function fmtDateTime(iso) {
  if (!iso) return ''
  try {
    const d = new Date(iso)
    if (isNaN(d.getTime())) return iso
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
  } catch { return iso }
}

/** Generate a timestamped output name: "VBT_20260524_143052" */
export function nowStamp() {
  const n = new Date()
  return `VBT_${n.getFullYear()}${pad(n.getMonth() + 1)}${pad(n.getDate())}_${pad(n.getHours())}${pad(n.getMinutes())}${pad(n.getSeconds())}`
}

/** Convert seconds to "M:SS" */
export function toMSS(s) {
  const m = Math.floor(s / 60)
  const sec = Math.floor(s % 60)
  return `${m}:${String(sec).padStart(2, '0')}`
}

// ── File size formatting ─────────────────────────────────────

/** Format raw bytes into human-readable string: B / KB / MB / GB */
export function fmtSize(bytes) {
  if (!bytes && bytes !== 0) return ''
  if (bytes === 0) return '0 B'
  const units = ['B', 'KB', 'MB', 'GB']
  let i = 0
  let s = bytes
  while (s >= 1024 && i < 3) { s /= 1024; i++ }
  return `${s.toFixed(i === 0 ? 0 : 1)} ${units[i]}`
}

/** Format MiB value: >= 1000 shows as GB, otherwise MB */
export function formatSizeMB(mb) {
  if (!mb && mb !== 0) return ''
  return +mb >= 1000 ? `${(+mb / 1000).toFixed(1)} GB` : `${+mb} MB`
}
