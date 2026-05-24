/**
 * debounceMessage — 同一类型操作在 3 秒窗口内合并为一条提醒
 *
 * 用法：
 *   import { debounceMessage, flushAll } from '@/utils/debounceMessage'
 *
 *   // 添加文件时
 *   debounceMessage('addVideo', '添加视频文件', addedCount)
 *
 *   // 删除文件时
 *   debounceMessage('deleteVideo', '删除视频文件', 1)
 *
 *   // 组件卸载时清理
 *   onUnmounted(() => flushAll())
 */

import { createDiscreteApi } from 'naive-ui'

const { message: msgApi } = createDiscreteApi(['message'], {
  placement: 'top-right',
  duration: 3000,
})

const WINDOW_MS = 3000

/**
 * @type {Object.<string, { total: number, opName: string, timer: number|null, firstContent: string|null }>}
 */
const pending = {}

/**
 * 立即 flush 指定 type 的 pending 消息
 * @param {string} type
 * @param {boolean} [immediate=false] - 是否立即显示（用于卸载时强制刷新）
 */
function flush(type, immediate = false) {
  const entry = pending[type]
  if (!entry) return

  if (entry.timer) {
    clearTimeout(entry.timer)
    entry.timer = null
  }

  const { total, opName, firstContent } = entry
  delete pending[type]

  if (total <= 0) return

  // 合并显示：同一类型多次 → "✅ 已成功{opName} {total}个文件/任务"
  // 单次 → 保留原始消息内容
  if (total === 1 && firstContent) {
    msgApi.success(firstContent)
  } else {
    msgApi.success(`✅ 已成功${opName} ${total}个文件`)
  }
}

/**
 * 注册一次操作结果（可能合并）
 *
 * @param {string}   type     - 操作类型标识，如 'addVideo' / 'deleteVideo' / 'extractAudio' / 'extractText'
 * @param {string}   opName   - 操作名称，用于合并后显示，如 '添加视频文件'
 * @param {number}   [count=1] - 本次操作涉及的文件/任务数
 * @param {string}   [content]  - 单次操作时的原始消息文本（仅 count=1 且未合并时使用）
 */
export function debounceMessage(type, opName, count = 1, content = null) {
  // 先 flush 其他类型的 pending（不同类操作不合并）
  for (const key of Object.keys(pending)) {
    if (key !== type) {
      flush(key)
    }
  }

  if (!pending[type]) {
    pending[type] = {
      total: 0,
      opName,
      timer: null,
      // 记录第一次的原始消息，用于单次不合并时还原
      firstContent: content,
    }
  }

  const entry = pending[type]
  entry.total += count

  // 如果是第一次且提供了原始消息，保存它
  if (content && !entry.firstContent) {
    entry.firstContent = content
  }

  // 重置 3 秒计时器
  if (entry.timer) clearTimeout(entry.timer)
  entry.timer = setTimeout(() => {
    flush(type)
  }, WINDOW_MS)
}

/**
 * 立即 flush 所有 pending 消息（用于组件卸载时清理）
 */
export function flushAll() {
  for (const key of Object.keys(pending)) {
    flush(key, true)
  }
}
