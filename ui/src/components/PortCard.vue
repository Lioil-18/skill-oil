<template>
  <n-drawer v-model:show="visible" :width="420" placement="right">
    <n-drawer-content title="🌐 API 端口配置" closable>
      <n-space vertical size="medium">
        <!-- Current Port -->
        <n-descriptions :column="1" bordered size="small">
          <n-descriptions-item label="当前端口">{{ currentPort }}</n-descriptions-item>
          <n-descriptions-item label="状态">
            <n-tag :type="portOk ? 'success' : 'error'" size="small">
              {{ portOk ? '✅ 正常' : '❌ 不可用' }}
            </n-tag>
          </n-descriptions-item>
          <n-descriptions-item label="地址">http://127.0.0.1:{{ currentPort }}</n-descriptions-item>
        </n-descriptions>

        <!-- Custom Port Input -->
        <n-form-item label="手动指定端口">
          <n-input-number
            v-model:value="customPort"
            :min="1024"
            :max="65535"
            placeholder="5000"
            style="width:100%"
          />
        </n-form-item>

        <n-alert type="warning" :show-icon="false" style="margin-top:-8px">
          修改端口后需要重启后端服务才能生效
        </n-alert>

        <!-- Action -->
        <n-space justify="start">
          <n-button type="primary" @click="onApply" :disabled="!customPort || customPort === currentPort">
            🔄 应用并重启
          </n-button>
        </n-space>
      </n-space>
    </n-drawer-content>
  </n-drawer>
</template>

<script setup>
import { ref, watch } from 'vue'
import { NDrawer, NDrawerContent, NFormItem, NInputNumber, NButton, NSpace, NDescriptions, NDescriptionsItem, NTag, NAlert, useMessage } from 'naive-ui'
import { useAppStore } from '../stores/app.js'

const props = defineProps({ show: Boolean })
const emit = defineEmits(['update:show', 'updated'])
const app = useAppStore()
const message = useMessage()

const visible = ref(false)
const currentPort = ref(5000)
const customPort = ref(null)
const portOk = ref(true)

watch(() => props.show, async (v) => {
  visible.value = v
  if (v) {
    // Detect current port from config
    try {
      const r = await window.vbt?.api?.configGet?.()
      if (r?.ok && r.config?.api?.port) {
        currentPort.value = r.config.api.port
        customPort.value = r.config.api.port
      }
    } catch { currentPort.value = 5000 }
    // Check port health
    try {
      const h = await window.vbt?.api?.health?.()
      portOk.value = h?.ok || false
    } catch { portOk.value = false }
  }
})
watch(visible, (v) => { if (!v) emit('update:show', false) })

async function onApply() {
  if (!customPort.value || customPort.value === currentPort.value) return
  try {
    await window.vbt?.api?.configUpdate?.({ api: { port: customPort.value } })
    message.info('端口已更新，正在重启后端服务...')
    // Restart the Python API server with the new port
    try {
      await window.vbt?.api?.restartServer?.()
    } catch { /* restartServer may not be bridged in older builds */ }
    // Wait for new server to be ready, then reload the page
    setTimeout(() => window.vbt?.window?.reload?.(), 2000)
  } catch (e) {
    message.error('端口更新失败: ' + e.message)
  }
}
</script>