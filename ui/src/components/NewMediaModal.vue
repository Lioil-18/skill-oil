<!-- 
  NewMediaModal.vue — 新媒体视频下载（即将上线占位）
  纯前端展示，无后端逻辑
-->
<template>
  <n-drawer v-model:show="visible" placement="right" :width="620">
    <n-drawer-content title="📱 新媒体视频下载" closable>
    <n-alert type="default" :bordered="true" style="margin-bottom:20px;background:#f0f7ff;border-color:#cce0ff">
      <div style="display:flex;align-items:flex-start;gap:8px">
        <span style="font-size:16px">🚀</span>
        <div>
          <span style="font-size:13px;color:#2080f0;font-weight:500">批量下载抖音、B 站、小红书等平台视频</span>
          <br />
          <span style="font-size:12px;color:#888">功能开发中，即将上线</span>
        </div>
      </div>
    </n-alert>

    <n-text depth="3" style="font-size:12px;margin-bottom:6px;display:block">视频链接（每行一条）</n-text>
    <n-input
      type="textarea"
      :rows="8"
      placeholder="https://www.douyin.com/video/..."
      style="margin-bottom:16px"
      disabled
    />

    <template #footer>
      <n-button type="primary" @click="visible = false">关闭</n-button>
    </template>
    </n-drawer-content>
  </n-drawer>
</template>

<script setup>
import { ref, computed } from 'vue'
import { NDrawer, NDrawerContent, NButton, NAlert, NText, NInput } from 'naive-ui'

const props = defineProps({ show: Boolean })
const emit = defineEmits(['update:show'])

const visible = computed({
  get: () => props.show,
  set: (v) => emit('update:show', v),
})
</script>
<style scoped>
</style>