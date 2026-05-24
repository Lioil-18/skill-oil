<template>
  <div class="records-tab">
    <n-space justify="end" style="margin-bottom:10px">
      <n-button size="small" type="error" @click="onClear" :loading="clearing" secondary>
        <template #icon><n-icon><trash-outline /></n-icon></template>
        清空记录
      </n-button>
      <n-button size="small" secondary @click="onRefresh" :loading="loading">
        <template #icon><n-icon><refresh-outline /></n-icon></template>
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

<script setup>
import { ref, h, onMounted } from 'vue'
import { NDataTable, NButton, NIcon, NSpace, NEmpty, NPopover, NTag, NModal, useMessage, useDialog } from 'naive-ui'
import { RefreshOutline, VideocamOutline, MusicalNotesOutline, DocumentTextOutline, FolderOpenOutline, CopyOutline, TrashOutline } from '@vicons/ionicons5'

const message = useMessage()
const dialog = useDialog()
const loading = ref(false)
const clearing = ref(false)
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

      // Build source info popover content (S4-4: enriched with path/size/mtime/md5)
      const srcPopover = srcs.length > 0
        ? h('div', { style: 'max-height:300px;overflow:auto;min-width:280px' }, [
            h('div', { style: 'font-size:12px;font-weight:600;margin-bottom:6px;color:#8892b0' }, '来源文件'),
            ...srcs.map((s, i) => h('div', { key: i, style: 'font-size:11px;color:#ccd6f6;padding:4px 0;border-bottom:1px solid #333' }, [
              // Line 1: icon + filename
              h('div', { style: 'display:flex;align-items:center;gap:4px;margin-bottom:2px' }, [
                h('span', { style: 'margin-right:2px' }, ['mp4','avi','mov','mkv','webm'].includes((s.name||'').split('.').pop()?.toLowerCase()) ? '🎬' : '📄'),
                h('span', { style: 'font-weight:500' }, s.name),
              ]),
              // Line 2: path (truncated)
              s.path ? h('div', { style: 'color:#666;font-size:10px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;margin-bottom:1px' }, s.path) : null,
              // Line 3: metadata chips
              h('div', { style: 'display:flex;gap:8px;color:#8892b0;font-size:10px' }, [
                s.size_mb ? h('span', null, s.size_mb + ' MB') : null,
                s.mtime ? h('span', null, s.mtime.slice(0, 10)) : null,
                s.md5 ? h('code', { style: 'font-size:10px;color:#18a058' }, s.md5.slice(0, 8)) : null,
              ].filter(Boolean)),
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

async function onClear() {
  dialog.warning({
    title: '清空所有记录',
    content: '此操作将清除所有处理记录（产出文件不受影响），且不可撤销。确定要继续吗？',
    positiveText: '确认清空',
    negativeText: '取消',
    onPositiveClick: async () => {
      clearing.value = true
      try {
        const r = await window.vbt?.api.clearRecords()
        if (r?.ok) {
          records.value = []
          message.success(`已清空 ${r.cleared || 0} 条记录`)
        } else {
          message.error('清空失败：' + (r?.error || '未知错误'))
        }
      } catch (e) {
        message.error('清空失败：' + (e?.message || e))
      } finally {
        clearing.value = false
      }
    }
  })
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
</script>

<style lang="scss" scoped>
.records-tab { max-width: 900px; margin: 0 auto; }
</style>