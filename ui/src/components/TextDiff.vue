<template>
  <div class="text-diff">
    <div class="diff-pane left-pane">
      <div class="pane-header">{{ leftTitle }}</div>
      <div class="pane-body">
        <pre v-if="mode==='plain'">{{ leftContent }}</pre>
        <pre v-else-if="mode==='json'" class="json-view">{{ jsonLeft }}</pre>
        <div v-else class="md-view" v-html="mdLeft"></div>
      </div>
    </div>
    <div class="diff-divider" />
    <div class="diff-pane right-pane">
      <div class="pane-header">{{ rightTitle }}</div>
      <div class="pane-body">
        <pre v-if="mode==='plain'">{{ rightContent }}</pre>
        <pre v-else-if="mode==='json'" class="json-view">{{ jsonRight }}</pre>
        <div v-else class="md-view" v-html="mdRight"></div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
const props = defineProps({
  leftTitle: { type: String, default: '原始' }, rightTitle: { type: String, default: '优化' },
  leftContent: { type: String, default: '' }, rightContent: { type: String, default: '' },
  mode: { type: String, default: 'plain' },
})
const jsonLeft = computed(() => { try { return JSON.stringify(JSON.parse(props.leftContent), null, 2) } catch { return props.leftContent } })
const jsonRight = computed(() => { try { return JSON.stringify(JSON.parse(props.rightContent), null, 2) } catch { return props.rightContent } })
const mdLeft = computed(() => simpleMd(props.leftContent))
const mdRight = computed(() => simpleMd(props.rightContent))
function simpleMd(text) {
  return text.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')
    .replace(/^### (.+)$/gm,'<h4>$1</h4>').replace(/^## (.+)$/gm,'<h3>$1</h3>').replace(/^# (.+)$/gm,'<h2>$1</h2>')
    .replace(/\*\*(.+?)\*\*/g,'<strong>$1</strong>').replace(/\*(.+?)\*/g,'<em>$1</em>')
    .replace(/^\- (.+)$/gm,'<li>$1</li>').replace(/^---$/gm,'<hr>').replace(/\n/g,'<br>')
}
</script>

<style lang="scss" scoped>
.text-diff { display: flex; gap: 0; border: 1px solid #e8eaed; border-radius: 8px; overflow: hidden; min-height: 300px; max-height: 500px; }
.diff-pane { flex: 1; display: flex; flex-direction: column; overflow: hidden; }
.pane-header { padding: 6px 12px; font-size: 12px; font-weight: 600; color: #666; background: #fafbfc; border-bottom: 1px solid #e8eaed; }
.pane-body { flex: 1; overflow-y: auto; padding: 12px; font-size: 13px; line-height: 1.6; white-space: pre-wrap; word-break: break-all; }
.diff-divider { width: 1px; background: #e8eaed; flex-shrink: 0; }
.left-pane .pane-body { background: #fafbfc; }
.right-pane .pane-body { background: #f6ffed; }
.json-view { font-family: 'Consolas', monospace; font-size: 12px; }
.md-view { font-size: 13px; line-height: 1.8; }
.md-view h2, .md-view h3, .md-view h4 { margin: 6px 0 4px; }
.md-view hr { border: none; border-top: 1px solid #e8eaed; margin: 8px 0; }
.md-view li { margin-left: 16px; }
</style>