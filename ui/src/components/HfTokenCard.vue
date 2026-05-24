<template>
  <n-drawer v-model:show="visible" :width="480" placement="right">
    <n-drawer-content title="🤗 HuggingFace Token" closable>
      <n-space vertical size="medium">
        <!-- Token Input -->
        <n-form-item label="Access Token">
          <n-input v-model:value="token" type="password" show-password-on="click"
            placeholder="hf_xxxxxxxxxxxxxxxxxxxxx" :disabled="testing" />
        </n-form-item>

        <!-- Action buttons (row 1) -->
        <n-space justify="start">
          <n-button type="primary" @click="onVerify" :loading="testing" :disabled="!token.trim()">
            🔍 验证
          </n-button>
          <n-button secondary @click="onSave" :disabled="!token.trim() || testing || !verifyResult?.ok">
            💾 保存
          </n-button>
          <n-button quaternary @click="onClear" :disabled="testing">
            🗑 清除
          </n-button>
          <n-button quaternary @click="showTokenGuide = true" size="small">
            ❓ 如何获取
          </n-button>
        </n-space>

        <!-- Verify Result -->
        <div v-if="verifyResult">
          <n-alert :type="verifyResult.ok ? 'success' : 'error'" :show-icon="false">
            <template #header>
              {{ verifyResult.ok ? '✅ 验证通过' : '❌ 验证失败' }}
            </template>
            <n-space vertical :size="4">
              <n-text v-if="verifyResult.ok && verifyResult.user">用户: {{ verifyResult.user }}</n-text>
              <n-text v-if="!verifyResult.ok">{{ verifyResult.error }}</n-text>
              <n-text v-if="!verifyResult.ok && verifyResult.solution" depth="3" style="font-size:12px">
                💡 {{ verifyResult.solution }}
              </n-text>
            </n-space>
          </n-alert>

          <!-- Save reminder (shown after successful verification) -->
          <n-alert v-if="verifyResult.ok && !savedResult" type="warning" :show-icon="false" style="margin-top:8px">
            ⚠️ 验证通过！请点击"保存"按钮以启用 Token
          </n-alert>

          <!-- Agreement Status (shown after successful verify) -->
          <n-card v-if="verifyResult.ok && verifyResult.agreements" size="small" style="margin-top:8px"
            :bordered="true">
            <template #header>📋 pyannote 模型协议状态</template>
            <div v-for="(accepted, modelId) in verifyResult.agreements" :key="modelId" class="agreement-row">
              <n-icon :color="accepted ? '#18a058' : '#d03050'" :size="16">
                <checkmark-circle v-if="accepted" />
                <close-circle v-else />
              </n-icon>
              <n-text :depth="accepted ? 2 : 1" style="font-size:13px">{{ modelId }}</n-text>
              <n-tag :type="accepted ? 'success' : 'error'" size="tiny">{{ accepted ? '已接受' : '未接受' }}</n-tag>
            </div>
            <n-button v-if="hasUnaccepted" size="small" type="warning" secondary
              @click="showAgreementGuide = true" style="margin-top:8px">
              📝 查看接受协议步骤
            </n-button>
          </n-card>
        </div>

        <!-- Save Result -->
        <n-alert v-if="savedResult" :type="savedResult.ok ? 'success' : 'error'" :show-icon="false">
          {{ savedResult.ok ? '✅ Token 已保存' : '❌ 保存失败: ' + String(savedResult.error || '未知错误') }}
        </n-alert>

        <n-divider />

        <n-text depth="3" style="font-size:12px">
          需要 HuggingFace Access Token 才能使用字幕提取功能。
          Token 存储在用户配置目录，仅本机可见。
        </n-text>
      </n-space>
    </n-drawer-content>

    <!-- Token获取引导弹窗 -->
    <n-modal v-model:show="showTokenGuide" preset="card" title="🔑 如何获取 HuggingFace Token" style="width:560px">
      <n-steps :current="1" vertical size="small">
        <n-step title="1. 注册 HuggingFace 账号">
          <template #description>
            前往 <n-button text type="info" @click="openUrl('https://huggingface.co/join')" size="tiny">
              HuggingFace 注册页 →
            </n-button> 注册免费账号（如已注册可跳过此步）
          </template>
        </n-step>
        <n-step title="2. 创建 Access Token">
          <template #description>
            前往 <n-button text type="info" @click="openUrl('https://huggingface.co/settings/tokens')" size="tiny">
              Token 设置页 →
            </n-button>，点击"Create new token"，选择 <b>Read</b> 类型，填写名称（如"vbt"）后生成。
            生成的 Token 以 <b>hf_</b> 开头。
          </template>
        </n-step>
        <n-step title="3. 粘贴验证">
          <template #description>
            将生成的 Token 粘贴到上方输入框，点击「验证」确认有效，再点击「保存」。
          </template>
        </n-step>
      </n-steps>
      <template #footer>
        <n-button @click="showTokenGuide = false">知道了</n-button>
      </template>
    </n-modal>

    <!-- 协议接受引导弹窗 -->
    <n-modal v-model:show="showAgreementGuide" preset="card" title="📋 接受 pyannote 模型使用协议" style="width:560px">
      <n-space vertical size="medium">
        <n-text>使用说话人识别功能需要接受以下两个模型的<b>使用协议</b>（免费）：</n-text>
        <n-steps :current="1" vertical size="small">
          <n-step title="模型 1: speaker-diarization-3.1">
            <template #description>
              <n-button text type="info" size="tiny" @click="openUrl('https://huggingface.co/pyannote/speaker-diarization-3.1')">
                打开模型页面 →
              </n-button>，填写信息并点击 <b>Agree and access repository</b>
            </template>
          </n-step>
          <n-step title="模型 2: segmentation-3.0">
            <template #description>
              <n-button text type="info" size="tiny" @click="openUrl('https://huggingface.co/pyannote/segmentation-3.0')">
                打开模型页面 →
              </n-button>，填写信息并点击 <b>Agree and access repository</b>
            </template>
          </n-step>
        </n-steps>
        <n-alert type="warning" :show-icon="false" style="margin-top:4px">
          ⚠️ 接受协议后，回到上方点击 <b>"验证"</b> 按钮确认协议状态更新。
        </n-alert>
      </n-space>
      <template #footer>
        <n-button type="primary" @click="showAgreementGuide = false; onVerify()" :loading="testing">
          🔄 我已接受协议，重新验证
        </n-button>
        <n-button @click="showAgreementGuide = false">关闭</n-button>
      </template>
    </n-modal>
  </n-drawer>
</template>

<script setup>
import { ref, watch, computed } from 'vue'
import {
  NDrawer, NDrawerContent, NFormItem, NInput, NButton, NSpace, NAlert, NDivider,
  NText, NTag, NIcon, NCard, NModal, NSteps, NStep, useMessage
} from 'naive-ui'
import { CheckmarkCircle, CloseCircle } from '@vicons/ionicons5'
import { useAppStore } from '../stores/app.js'

const props = defineProps({ show: Boolean })
const emit = defineEmits(['update:show', 'updated'])
const app = useAppStore()
const message = useMessage()

const visible = ref(false)
const token = ref('')
const testing = ref(false)
const verifyResult = ref(null)
const savedResult = ref(null)
const showTokenGuide = ref(false)
const showAgreementGuide = ref(false)

const hasUnaccepted = computed(() => {
  if (!verifyResult.value?.agreements) return false
  return Object.values(verifyResult.value.agreements).some(v => v === false)
})

watch(() => props.show, async (v) => {
  visible.value = v
  if (v) {
    token.value = ''; verifyResult.value = null; savedResult.value = null
    try {
      await app.loadConfigFromBackend()
      const savedToken = app.userConfig?.subtitle?.hf_token
      if (savedToken && savedToken.trim()) {
        // Token exists in backend config (may be masked). Show saved status.
        savedResult.value = { ok: true }
        // If unmasked, pre-fill + auto-verify to show agreement status
        if (!savedToken.includes('***')) {
          token.value = savedToken.trim()
          // Auto-verify silently in background to populate agreement status
          try {
            const r = await app.testHfToken(token.value.trim())
            verifyResult.value = r
          } catch (_) { /* silent — user can manually verify */ }
        } else {
          // Token is masked; request server-side agreement check via stored token
          try {
            const r = await app.testStoredHfToken()
            verifyResult.value = r
          } catch (_) { /* silent — user can manually verify */ }
        }
      }
    } catch (_) { /* load failed silently */ }
  } else { showTokenGuide.value = false; showAgreementGuide.value = false }
})
watch(visible, (v) => { if (!v) emit('update:show', false) })

async function onVerify() {
  if (!token.value.trim()) return
  testing.value = true
  verifyResult.value = null
  try {
    const r = await app.testHfToken(token.value.trim())
    verifyResult.value = r
  } catch (e) {
    verifyResult.value = { ok: false, error: e.message, solution: '请检查网络连接后重试' }
  } finally { testing.value = false }
}

async function onSave() {
  if (!token.value.trim()) return
  // Auto-verify if not already verified
  if (!verifyResult.value?.ok) {
    await onVerify()
    if (!verifyResult.value?.ok) return
  }
  const result = await app.saveSubtitleConfig(token.value.trim())
  const errStr = typeof result.error === 'string' ? result.error : (result.error?.message || JSON.stringify(result.error) || '保存失败')
  savedResult.value = result.ok ? { ok: true } : { ok: false, error: errStr }
  if (result.ok) {
    message.success('Token 已保存到用户配置')
    emit('updated')
  } else {
    message.error('保存失败: ' + errStr)
  }
}

function onClear() {
  token.value = ''
  verifyResult.value = null
  savedResult.value = null
  app.saveSubtitleConfig('').then(() => {
    message.info('Token 已清除')
    emit('updated')
  })
}

function openUrl(url) {
  window.vbt?.shell?.openExternal(url)
}
</script>

<style scoped>
.agreement-row { display: flex; align-items: center; gap: 8px; padding: 4px 0; }
</style>
