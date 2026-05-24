<!-- 
  LlmDrawer.vue — LLM 配置抽屉
  功能: API Key/地址配置、模型选择、测试连接、Prompt模板、保存/重置
-->
<template>
  <n-drawer v-model:show="localShow" placement="right" :width="720">
    <n-drawer-content title="🤖 LLM 配置">
      <!-- LLM 总开关 -->
      <n-alert type="info" :bordered="true" style="margin-bottom:16px">
        <template #header>
          <n-space align="center" justify="space-between">
            <n-space align="center" :size="12">
              <n-icon :size="22" :color="statusIconColor">
                <checkmark-circle-outline v-if="testPassed" />
                <close-circle-outline v-else-if="testFailed" />
                <alert-circle-outline v-else />
              </n-icon>
              <span style="font-size:14px">{{ statusLabel }}</span>
            </n-space>
            <n-space align="center" :size="8">
              <span style="font-size:12px;color:#999">LLM 功能</span>
              <n-switch v-model:value="app.llmEnabled" size="small" />
            </n-space>
          </n-space>
        </template>
      </n-alert>

      <!-- 配置表单 -->
      <n-card size="small">
        <n-form label-placement="left" :label-width="80">
          <n-form-item label="提供商">
            <n-select
              v-model:value="localCfg.provider"
              :options="providerOptions"
              @update:value="onProviderChange"
              placeholder="选择 LLM 提供商"
            />
          </n-form-item>
          <n-form-item label="模型">
            <n-select
              v-model:value="localCfg.model"
              :options="modelOptions"
              :disabled="!localCfg.provider || localCfg.provider === 'custom'"
              placeholder="选择模型"
              filterable
              :loading="modelsLoading"
            />
          </n-form-item>
          <n-form-item label="API 地址">
            <n-input
              v-model:value="localCfg.apiBase"
              placeholder="https://api.example.com/v1"
              :disabled="!localCfg.provider"
            />
          </n-form-item>
          <n-form-item label="API Key">
            <n-input
              v-model:value="localCfg.apiKey"
              type="password"
              show-password-on="click"
              placeholder="sk-..."
              :disabled="localCfg.provider === 'ollama'"
            />
          </n-form-item>
          <n-form-item label="超时（秒）">
            <n-input-number
              v-model:value="localCfg.timeout"
              :min="5"
              :max="300"
              :step="5"
              style="width:120px"
            />
          </n-form-item>
          <n-form-item label="重试次数">
            <n-input-number
              v-model:value="localCfg.retries"
              :min="0"
              :max="10"
              :step="1"
              style="width:120px"
            />
          </n-form-item>
        </n-form>
      </n-card>

      <!-- Prompt 模板 -->
      <n-card size="small" style="margin-top:12px">
        <n-form-item label="Prompt 模板" label-placement="left">
          <n-input
            v-model:value="promptText"
            type="textarea"
            :rows="6"
            placeholder="自定义 LLM 提示词模板..."
          />
        </n-form-item>
        <n-button size="tiny" secondary @click="resetPrompt" style="margin-top:8px">🔄 恢复默认模板</n-button>
      </n-card>

      <!-- 操作按钮 -->
      <n-space vertical :size="10" style="margin-top:16px">
        <n-button
          block
          type="primary"
          @click="onTest"
          :loading="testing"
          :disabled="!canTest"
        >🔌 测试连接</n-button>
        <n-button
          block
          secondary
          @click="onSaveAll"
          :disabled="!hasConfig"
        >💾 保存配置</n-button>
        <n-button
          block
          secondary
          type="error"
          @click="onReset"
          :disabled="!hasConfig"
        >🗑️ 重置配置</n-button>
      </n-space>

      <template #footer>
        <n-button @click="localShow = false">关闭</n-button>
      </template>
    </n-drawer-content>
  </n-drawer>
</template>

<script setup>
import { ref, reactive, computed, watch } from 'vue'
import {
  NDrawer, NDrawerContent, NCard, NSpace, NTag, NButton, NIcon, NText,
  NForm, NFormItem, NSelect, NInput, NInputNumber, NAlert, NSwitch, useMessage,
} from 'naive-ui'
import { CheckmarkCircleOutline, CloseCircleOutline, AlertCircleOutline } from '@vicons/ionicons5'
import { useAppStore } from '../stores/app.js'

const props = defineProps({ show: Boolean })
const emit = defineEmits(['update:show', 'updated'])
const app = useAppStore()
const message_ = useMessage()

const localShow = computed({
  get: () => props.show,
  set: (v) => emit('update:show', v),
})

// Local config (copy from store to avoid mutating directly)
const localCfg = reactive({
  provider: '',
  model: '',
  apiBase: '',
  apiKey: '',
  timeout: 60,
  retries: 2,
})

// Prompt template
const promptText = ref('')
const defaultPrompt = [
  '你是一个专业的视频文案优化助手。',
  '- 保持原意不变',
  '- 优化语句流畅度',
  '- 去除口语化冗余',
].join('\n')

// Status
const testing = ref(false)
const testPassed = ref(false)
const testFailed = ref(false)
const modelsLoading = ref(false)

function syncFromStore() {
  localCfg.provider = app.llmConfig.provider || ''
  localCfg.model = app.llmConfig.model || ''
  localCfg.apiBase = app.llmConfig.apiBase || ''
  localCfg.apiKey = app.llmConfig.apiKey || ''
  localCfg.timeout = app.llmConfig.timeout || 60
  localCfg.retries = app.llmConfig.retries || 2
  promptText.value = app.promptTemplate || ''
}

function saveToStore() {
  app.llmConfig.provider = localCfg.provider
  app.llmConfig.model = localCfg.model
  app.llmConfig.apiBase = localCfg.apiBase
  app.llmConfig.apiKey = localCfg.apiKey
  app.llmConfig.timeout = localCfg.timeout
  app.llmConfig.retries = localCfg.retries
  app.promptTemplate = promptText.value
  app.persistLlmConfig?.()
}

function resetPrompt() {
  promptText.value = defaultPrompt
  message_.info('已恢复默认模板')
}

const providerOptions = computed(() =>
  app.providers.map(p => ({ label: p.name, value: p.id }))
)
const modelOptions = computed(() => {
  const p = app.providers.find(p => p.id === localCfg.provider)
  return (p?.models || []).map(m => ({ label: m, value: m }))
})
const canTest = computed(() =>
  !!localCfg.provider && !!localCfg.model &&
  (!!localCfg.apiKey || localCfg.provider === 'ollama') &&
  !testing.value
)
const hasConfig = computed(() =>
  !!localCfg.provider && !!localCfg.model
)

const statusAlertType = computed(() => {
  if (testPassed.value) return 'success'
  if (testFailed.value) return 'warning'
  if (hasConfig.value) return 'info'
  return 'default'
})

const statusIconColor = computed(() => {
  if (testPassed.value) return '#18a058'
  if (testFailed.value) return '#f0a020'
  return '#999'
})

const statusLabel = computed(() => {
  if (testPassed.value) return '连接正常'
  if (testFailed.value) return '连接测试失败'
  if (hasConfig.value) return '已配置，未测试'
  return '尚未配置'
})

function onProviderChange() {
  const p = app.providers.find(p => p.id === localCfg.provider)
  if (p && p.apiBase) {
    localCfg.apiBase = p.apiBase
  }
  if (p && p.models && p.models.length > 0) {
    localCfg.model = p.models[0]
  }
}

async function onTest() {
  testing.value = true
  testPassed.value = false
  testFailed.value = false
  try {
    const plainCfg = JSON.parse(JSON.stringify(localCfg))
    const r = await window.vbt?.api.llmTest(plainCfg)
    if (r?.ok) {
      testPassed.value = true
      message_.success('连接成功')
    } else {
      testFailed.value = true
      message_.error(r?.error?.msg || '连接失败')
    }
  } catch (e) {
    testFailed.value = true
    message_.error('连接异常: ' + (e.message || ''))
  } finally {
    testing.value = false
  }
}

function onSaveAll() {
  saveToStore()
  emit('updated')
  message_.success('LLM 配置已保存')
}

function onReset() {
  // Restore to defaults without persisting to store yet
  localCfg.provider = ''
  localCfg.model = ''
  localCfg.apiBase = ''
  localCfg.apiKey = ''
  localCfg.timeout = 60
  localCfg.retries = 2
  promptText.value = ''
  testPassed.value = false
  testFailed.value = false
  // Do NOT auto-save — let user confirm with onSaveAll
  emit('updated')
  message_.info('表单已重置，点击"保存配置"生效')
}

watch(() => props.show, async (v) => {
  if (v) {
    syncFromStore()
    // Auto-test to keep external/internal status consistent
    if (hasConfig.value) {
      await onTest()
    } else {
      testPassed.value = false
      testFailed.value = false
    }
  }
})
</script>

<style scoped>
</style>