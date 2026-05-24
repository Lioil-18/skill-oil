<template>
  <n-drawer v-model:show="showDialog" placement="right" :width="680">
    <n-drawer-content title="🔗 数据关系" closable>
      <!-- 搜索栏 -->
      <div class="rel-search">
        <n-input
          v-model:value="searchText"
          placeholder="搜索文件名或 MD5..."
          clearable
          @keyup.enter="doSearch"
        >
          <template #prefix>
            <n-icon :size="16"><SearchOutline /></n-icon>
          </template>
        </n-input>
        <n-button size="small" @click="doSearch">搜索</n-button>
        <n-button size="small" @click="doRefresh" :loading="refreshing">
          <template #icon><n-icon :size="14"><RefreshOutline /></n-icon></template>
          刷新
        </n-button>
      </div>

      <!-- 标签切换 -->
      <div class="rel-tabs">
        <n-radio-group v-model:value="filterType" size="small" @update:value="doSearch">
          <n-radio-button value="all">全部</n-radio-button>
          <n-radio-button value="audio">视频↔音频</n-radio-button>
          <n-radio-button value="text">视频↔文案</n-radio-button>
          <n-radio-button value="subtitle">视频↔字幕</n-radio-button>
        </n-radio-group>
      </div>

      <!-- 加载状态 -->
      <div v-if="loading" class="rel-loading">加载中...</div>
      <div v-else-if="errorMsg" class="rel-error">{{ errorMsg }}</div>

      <!-- 数据表格 -->
      <div v-else class="rel-table-wrap">
        <n-data-table
          :columns="columns"
          :data="rows"
          :row-key="(r) => r.id"
          :max-height="420"
          size="small"
          striped
          virtual-scroll
        />
        <div v-if="rows.length === 0" class="rel-empty">暂无关联数据</div>
      </div>

      <!-- 底部统计 -->
      <div class="rel-footer">
        <span v-if="totalCount > 0">共 {{ totalCount }} 条关联关系</span>
        <span v-else>关联关系表为空 — 请先执行音频/文案提取生成关联</span>
      </div>
    </n-drawer-content>
  </n-drawer>

  <!-- 缺失文件处理对话框 -->
  <n-modal
    v-model:show="showMissingDialog"
    preset="card"
    title="文件地址更新"
    style="width: 420px"
    :mask-closable="true"
    @update:show="onMissingDialogClose"
  >
    <div style="margin-bottom: 16px; font-size: 14px;">
      当前文件不存在，是否更新文件地址？
    </div>
    <div
      v-if="missingFile"
      style="font-size: 12px; color: #999; word-break: break-all; margin-bottom: 8px;"
    >
      文件角色：{{ missingFile.which === 'source' ? '源文件' : typeLabel(missingFile.row.relation_type) }}
    </div>
    <template #footer>
      <n-button size="small" @click="showMissingDialog = false" quaternary>取消</n-button>
      <n-button
        size="small"
        type="primary"
        @click="handleUpdateFileAddress"
        :loading="updatingAddress"
      >
        更新文件地址
      </n-button>
    </template>
  </n-modal>
</template>

<script setup>
import { ref, computed, watch, h } from 'vue'
import {
  NModal, NDrawer, NDrawerContent, NInput, NButton,
  NRadioGroup, NRadioButton, NDataTable, NIcon, NPopover, useMessage
} from 'naive-ui'
import {
  SearchOutline, FolderOpenOutline, RefreshOutline, AlertCircleOutline
} from '@vicons/ionicons5'

const props = defineProps({
  show: { type: Boolean, default: false }
})
const emit = defineEmits(['update:show'])

const showDialog = computed({
  get: () => props.show,
  set: (v) => emit('update:show', v)
})

const searchText = ref('')
const filterType = ref('all')
const rows = ref([])
const totalCount = ref(0)
const loading = ref(false)
const errorMsg = ref('')
const refreshing = ref(false)
const message = useMessage()

// ── Module 3: missing file state ──
const missingFile = ref(null)       // { row, which, path }
const showMissingDialog = ref(false)
const updatingAddress = ref(false)

// ── Table columns ──
const columns = [
  { title: 'ID', key: 'id', width: 60, ellipsis: { tooltip: true } },
  { title: '源文件', key: 'source_name', width: 180, render: (row) => fileCell(row, 'source') },
  { title: '关联类型', key: 'relation_label', width: 80 },
  { title: '关联文件', key: 'target_name', width: 180, render: (row) => fileCell(row, 'target') },
  { title: 'MD5', key: 'source_md5_short', width: 80, ellipsis: { tooltip: true } },
  { title: '操作', key: 'actions', width: 60, render: (row) => {
    return h(NPopover, {
      trigger: 'click',
      style: { maxWidth: '360px', padding: '8px' }
    }, {
      trigger: () => h(NButton, { size: 'tiny', text: true }, { default: () => '详情' }),
      default: () => h('div', { style: 'font-size:12px;line-height:1.8' }, [
        h('div', [h('strong', 'ID: '), row.id]),
        h('div', [h('strong', '源文件: '), h('span', { style: 'word-break:break-all' }, row.source_path)]),
        h('div', [h('strong', '源MD5: '), row.source_md5]),
        h('div', [h('strong', '关联类型: '), row.relation_label]),
        h('div', [h('strong', '关联文件: '), h('span', { style: 'word-break:break-all' }, row.target_path)]),
        h('div', [h('strong', '关联MD5: '), row.related_md5])
      ])
    })
  }}
]

// ── Rendering helpers ──
function fileCell(row, which) {
  const name = which === 'source' ? row.source_name : row.target_name
  const path = which === 'source' ? row.source_path : row.target_path
  const exists = which === 'source' ? row._sourceExists : row._targetExists
  const isMissing = exists === false

  return h('div', { style: 'display:flex;align-items:center;gap:4px' }, [
    h('span', { style: 'overflow:hidden;text-overflow:ellipsis;white-space:nowrap', title: name }, name),
    h(NButton, {
      size: 'tiny',
      text: true,
      style: { flexShrink: 0, padding: '0 2px', color: isMissing ? '#e63946' : undefined },
      onClick: (e) => { e.stopPropagation(); onFileIconClick(row, which) }
    }, {
      icon: () => h(NIcon, null, {
        default: () => isMissing ? h(AlertCircleOutline) : h(FolderOpenOutline)
      })
    })
  ])
}

// ── File icon click handler ──
async function onFileIconClick(row, which) {
  const path = which === 'source' ? row.source_path : row.target_path
  if (!path) return

  // Re-check existence on click
  const exists = await checkExists(path)
  if (which === 'source') { row._sourceExists = exists }
  else                     { row._targetExists = exists }

  if (exists) {
    try {
      await window.vbt?.shell.showItemInFolder(path)
    } catch {
      message.warning('无法打开文件所在位置')
    }
  } else {
    // Module 3: missing file dialog
    missingFile.value = { row, which, path }
    showMissingDialog.value = true
  }
}

function onMissingDialogClose(visible) {
  if (!visible) { missingFile.value = null }
}

// ── Module 3: update file address with MD5 verification ──
async function handleUpdateFileAddress() {
  if (!missingFile.value) return
  const { row, which } = missingFile.value
  const relationType = row.relation_type

  // Build file-type filters
  let filters
  if (which === 'source') {
    filters = [{ name: '视频文件', extensions: ['mp4', 'mov', 'avi', 'mkv'] }]
  } else {
    const extMap = {
      audio:     [{ name: '音频文件', extensions: ['m4a', 'mp3'] }],
      text:      [{ name: '文案文件', extensions: ['txt', 'md'] }],
      subtitle:  [{ name: '字幕文件', extensions: ['srt', 'vtt', 'ass'] }],
      optimized: [{ name: '文案文件', extensions: ['txt', 'md'] }],
      summary:   [{ name: '文案文件', extensions: ['txt', 'md'] }],
    }
    filters = extMap[relationType] || [{ name: '所有文件', extensions: ['*'] }]
  }

  // Open single-file picker
  const result = await window.vbt?.dialog.selectFile({
    title: '选择文件更新地址',
    filters
  })
  if (!result || result.canceled || !result.path) return

  updatingAddress.value = true
  const newPath = result.path

  try {
    // Compute MD5 of the selected file
    const data = await window.vbt.api.computeHashes({ files: [newPath] })

    if (!data.ok || !data.hashes || !data.hashes.length) {
      message.error('无法计算文件MD5')
      return
    }

    const computedMd5 = data.hashes[0].md5
    const storedMd5 = which === 'source' ? row.source_md5 : row.related_md5

    if (!storedMd5 || computedMd5.toLowerCase() !== storedMd5.toLowerCase()) {
      message.error('文件MD5不匹配，无法更新该记录')
      return
    }

    // MD5 match → update row in-memory
    if (which === 'source') {
      row.source_path      = newPath
      row.source_name      = filename(newPath)
      row.source_md5       = computedMd5
      row.source_md5_short = computedMd5.slice(0, 8)
      row._sourceExists    = true
    } else {
      row.target_path      = newPath
      row.target_name      = filename(newPath)
      row.related_md5      = computedMd5
      row._targetExists    = true
    }
    rows.value = [...rows.value]
    message.success('文件地址更新成功')
  } catch (e) {
    console.error('[DataRelation] 更新文件地址失败:', e)
    message.error('更新文件地址失败: ' + e.message)
  } finally {
    updatingAddress.value = false
    showMissingDialog.value = false
    missingFile.value = null
  }
}

// ── Utilities ──
async function checkExists(path) {
  if (!path) return false
  try { return await window.vbt?.fs.fileExists(path) } catch { return false }
}

async function doRefresh() {
  console.log('[DataRelation] 刷新开始:', new Date().toLocaleTimeString())
  refreshing.value = true
  try {
    const checks = []
    for (const row of rows.value) {
      checks.push(
        checkExists(row.source_path).then(r => { row._sourceExists = r }),
        checkExists(row.target_path).then(r => { row._targetExists = r })
      )
    }
    await Promise.allSettled(checks)
    rows.value = [...rows.value]
    console.log('[DataRelation] 刷新完成:', new Date().toLocaleTimeString())
  } catch (e) {
    console.error('[DataRelation] 刷新失败:', e)
  } finally {
    refreshing.value = false
  }
}

async function doSearch() {
  loading.value = true
  errorMsg.value = ''
  try {
    const rawType = filterType.value === 'all' ? '' : filterType.value
    const data = await window.vbt.api.relations({
      type: rawType,
      search: searchText.value.trim(),
      page: '1',
      limit: '500'
    })
    if (data.ok) {
      rows.value = (data.relations || []).map(r => ({
        ...r,
        source_name:      filename(r.source_path),
        target_name:      filename(r.target_path),
        source_md5_short: (r.source_md5 || '').slice(0, 8),
        relation_label:   typeLabel(r.relation_type),
        _sourceExists:    null,
        _targetExists:    null
      }))
      totalCount.value = data.total || rows.value.length
      doRefresh()
    } else {
      errorMsg.value = data.error || '查询失败'
    }
  } catch (e) {
    errorMsg.value = '请求失败: ' + (e?.message || e || '未知错误')
  } finally {
    loading.value = false
  }
}

function filename(p) {
  if (!p) return ''
  const parts = p.replace(/\\/g, '/').split('/')
  return parts[parts.length - 1] || p
}

function typeLabel(t) {
  const map = {
    audio: '音频', text: '文案', subtitle: '字幕',
    optimized: '优化', summary: '总结'
  }
  return map[t] || t
}

// ── Open: load data ──
watch(() => props.show, (val) => {
  if (val) doSearch()
})
</script>

<style scoped>
.rel-search {
  display: flex;
  gap: 8px;
  margin-bottom: 12px;
}
.rel-search .n-input {
  flex: 1;
}
.rel-tabs {
  margin-bottom: 12px;
}
.rel-loading, .rel-error, .rel-empty {
  padding: 40px 0;
  text-align: center;
  color: #999;
}
.rel-error { color: #e63946; }
.rel-table-wrap {
  margin-bottom: 12px;
}
.rel-footer {
  padding-top: 8px;
  border-top: 1px solid #eee;
  font-size: 12px;
  color: #999;
}
</style>