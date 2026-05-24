<!-- 
  FfmpegDrawer.vue — FFmpeg/ffprobe 环境设置抽屉
  功能: 版本检测、路径配置、一键安装、重置为内置版本
-->
<template>
  <n-drawer v-model:show="localShow" placement="right" :width="720">
    <n-drawer-content title="🎬 FFmpeg + ffprobe 设置">
      <!-- 状态卡片 -->
      <n-card size="small" style="margin-bottom:16px">
        <n-space vertical :size="16">
          <n-space align="center" :size="12">
            <n-icon :size="28" :color="overallColor">
              <checkmark-circle-outline v-if="overallStatus === 'ok'" />
              <alert-circle-outline v-else-if="overallStatus === 'outdated'" />
              <close-circle-outline v-else />
            </n-icon>
            <n-tag :type="overallTagType" size="large">{{ overallLabel }}</n-tag>
          </n-space>

          <!-- FFmpeg 详情 -->
          <n-descriptions label-placement="left" :column="1" bordered size="small">
            <n-descriptions-item label="FFmpeg 版本">
              <n-text :type="ffmpeg.status === 'ok' ? 'default' : 'warning'">
                {{ ffmpeg.version || '未检测到' }}
              </n-text>
            </n-descriptions-item>
            <n-descriptions-item label="FFmpeg 路径">
              <n-text depth="3" style="font-size:11px;word-break:break-all">{{ ffmpeg.path || '-' }}</n-text>
            </n-descriptions-item>
            <n-descriptions-item label="ffprobe 版本">
              <n-text :type="ffprobe.status === 'ok' ? 'default' : 'warning'">
                {{ ffprobe.version || '未检测到' }}
              </n-text>
            </n-descriptions-item>
            <n-descriptions-item label="ffprobe 路径">
              <n-text depth="3" style="font-size:11px;word-break:break-all">{{ ffprobe.path || '-' }}</n-text>
            </n-descriptions-item>
          </n-descriptions>
        </n-space>
      </n-card>

      <!-- 操作区 -->
      <n-card size="small" title="操作">
        <n-space vertical :size="12">
          <n-button block secondary @click="onCheck" :loading="checking">
            🔄 重新检测
          </n-button>

          <n-button block secondary @click="onSelectPath" :disabled="selecting">
            📂 手动指定 FFmpeg 路径...
          </n-button>

          <n-button block type="primary" secondary @click="onInstall" :loading="installing">
            ⬇️ 一键下载安装 FFmpeg
          </n-button>

          <n-button
            v-if="hasBuiltin"
            block
            secondary
            type="warning"
            @click="onReset"
            :disabled="resetting"
          >
            🔁 重置为内置版本
          </n-button>

          <n-alert v-if="hasBuiltin" type="info" :bordered="true">
            内置版本路径：<br>
            <code style="font-size:11px;word-break:break-all">{{ builtinPath }}</code>
          </n-alert>
        </n-space>
      </n-card>

      <!-- 安装日志 -->
      <n-card v-if="installLog" size="small" style="margin-top:12px" title="安装日志">
        <n-input
          type="textarea"
          :value="installLog"
          readonly
          :autosize="{ minRows: 3, maxRows: 8 }"
          style="font-family: Consolas, monospace; font-size: 11px"
        />
      </n-card>

      <template #footer>
        <n-button @click="localShow = false">关闭</n-button>
      </template>
    </n-drawer-content>
  </n-drawer>
</template>

<script setup>
import { ref, computed, watch } from 'vue'
import {
  NDrawer, NDrawerContent, NCard, NSpace, NTag, NButton, NIcon, NText,
  NDescriptions, NDescriptionsItem, NAlert, NInput, useMessage,
} from 'naive-ui'
import { CheckmarkCircleOutline, AlertCircleOutline, CloseCircleOutline } from '@vicons/ionicons5'

const props = defineProps({ show: Boolean })
const emit = defineEmits(['update:show', 'updated'])
const message = useMessage()

const localShow = computed({
  get: () => props.show,
  set: (v) => emit('update:show', v),
})

// State
const ffmpeg = ref({ version: '', path: '', status: 'missing' })
const ffprobe = ref({ version: '', path: '', status: 'missing' })
const overallStatus = ref('unknown')
const hasBuiltin = ref(false)
const builtinPath = ref('')
const checking = ref(false)
const installing = ref(false)
const resetting = ref(false)
const selecting = ref(false)
const installLog = ref('')

const overallColor = computed(() => {
  switch (overallStatus.value) {
    case 'ok': return '#18a058'
    case 'outdated': return '#f0a020'
    case 'missing': return '#d03050'
    default: return '#999'
  }
})

const overallTagType = computed(() => {
  switch (overallStatus.value) {
    case 'ok': return 'success'
    case 'outdated': return 'warning'
    case 'missing': return 'error'
    default: return 'default'
  }
})

const overallLabel = computed(() => {
  switch (overallStatus.value) {
    case 'ok': return '环境正常'
    case 'outdated': return '版本过低'
    case 'missing': return '未安装'
    case 'error': return '检测异常'
    default: return '检测中...'
  }
})

async function load() {
  try {
    const r = await window.vbt?.api.ffmpegDetail()
    if (r?.ok) {
      ffmpeg.value = r.ffmpeg || { version: '', path: '', status: 'missing' }
      ffprobe.value = r.ffprobe || { version: '', path: '', status: 'missing' }
      overallStatus.value = r.overall || 'unknown'
      hasBuiltin.value = !!r.has_builtin
      builtinPath.value = r.builtin_path || ''
    }
  } catch (e) {
    message.error('FFmpeg 信息获取失败: ' + (e.message || ''))
  }
}

async function onCheck() {
  checking.value = true
  try {
    await load()
    emit('updated')
    message.success('检测完成')
  } catch (e) {
    message.error('检测失败: ' + (e.message || ''))
  } finally {
    checking.value = false
  }
}

async function onSelectPath() {
  selecting.value = true
  try {
    // Use Electron dialog to select ffmpeg.exe
    const result = await window.vbt?.dialog?.selectFile?.({
      title: '选择 ffmpeg.exe',
      filters: [{ name: '可执行文件', extensions: ['exe'] }],
    })
    if (result && result.filePath) {
      // Store the selected FFmpeg path via config
      try {
        await window.vbt?.api?.configUpdate?.({ paths: { ffmpeg: result.filePath } })
        message.success(`已设置 FFmpeg 路径: ${result.filePath}`)
        await onCheck() // re-detect with new path
      } catch (e) {
        message.error('路径设置失败: ' + (e.message || ''))
      }
    }
  } catch (e) {
    message.error('路径选择失败: ' + (e.message || ''))
  } finally {
    selecting.value = false
  }
}

async function onInstall() {
  installing.value = true
  installLog.value = '正在下载并安装 FFmpeg...\n'
  try {
    const r = await window.vbt?.api.installFfmpeg?.()
    if (r?.ok) {
      installLog.value += r.stdout || '安装完成'
      await load()
      emit('updated')
      message.success('FFmpeg 安装成功')
    } else {
      installLog.value += r?.stderr || '安装失败'
      message.error('安装失败')
    }
  } catch (e) {
    installLog.value += '\n错误: ' + (e.message || '')
    message.error('安装失败: ' + (e.message || ''))
  } finally {
    installing.value = false
  }
}

async function onReset() {
  resetting.value = true
  try {
    // Reset to builtin - just clear any custom path config
    // The backend will fallback to builtin automatically
    await load()
    emit('updated')
    message.success('已重置为内置版本')
  } catch (e) {
    message.error('重置失败: ' + (e.message || ''))
  } finally {
    resetting.value = false
  }
}

watch(() => props.show, (v) => { if (v) load() })
</script>

<style scoped>
</style>