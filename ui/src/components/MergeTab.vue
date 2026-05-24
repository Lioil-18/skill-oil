<template>
  <div class="merge-tab">
    <n-card title="📹 视频文件" size="small" class="section-card">
      <FileSourceCard />
    </n-card>

    <n-alert v-if="dupWarning" type="warning" :bordered="false" closable @close="dupWarning = null">
      <template #header>检测到 {{ dupWarning.count }} 个重复文件</template>
      建议在合并前处理重复文件，避免输出冗余内容。
    </n-alert>

    <n-card size="small" class="section-card" v-if="merge.files.length > 0">
      <template #header>
        <span>⚙️ 合并参数</span>
        <n-tooltip trigger="hover" placement="top">
          <template #trigger><n-icon size="14" color="#999" style="cursor:help;margin-left:6px"><help-circle-outline /></n-icon></template>
          默认执行H.264，视频编码libx264，音频编码aac；CRF参考：0=无损 | 18=视觉无损 | 23=默认 | 28=良好 | 35+=极小体积
        </n-tooltip>
      </template>
      <n-grid cols="4" x-gap="12" y-gap="8">
        <n-grid-item>
          <n-form-item label-placement="left" :show-feedback="false">
            <template #label>
              CRF 质量
              <n-tooltip trigger="hover" placement="top">
                <template #trigger><n-icon size="14" color="#999" style="cursor:help"><help-circle-outline /></n-icon></template>
                CRF（恒定质量因子）控制视频画质与文件大小的平衡。值越低画质越好但文件越大，值越高压缩越强但画质下降明显。推荐范围 18-28。
              </n-tooltip>
            </template>
            <n-slider v-model:value="merge.mergeConfig.crf" :min="0" :max="51" :step="1" :marks="{ 0:'0', 51:'51' }" class="crf-slider" />
          </n-form-item>
        </n-grid-item>
        <n-grid-item>
          <n-form-item label-placement="left" :show-feedback="false">
            <template #label>
              编码预设
              <n-tooltip trigger="hover" placement="top">
                <template #trigger><n-icon size="14" color="#999" style="cursor:help"><help-circle-outline /></n-icon></template>
                控制编码速度与压缩效率的平衡。faster 编码快但文件较大，slower 编码慢但压缩率更高。推荐 medium 或 slow。
              </n-tooltip>
            </template>
            <n-select v-model:value="merge.mergeConfig.preset" :options="presetOptions" size="small" />
          </n-form-item>
        </n-grid-item>
        <n-grid-item>
          <n-form-item label-placement="left" :show-feedback="false">
            <template #label>
              视频编码器
              <n-tooltip trigger="hover" placement="top">
                <template #trigger><n-icon size="14" color="#999" style="cursor:help"><help-circle-outline /></n-icon></template>
                NVENC 硬件编码器可极大加速视频处理（通常 3-10×），但需要 NVIDIA 显卡驱动支持。
              </n-tooltip>
            </template>
            <n-select v-model:value="merge.mergeConfig.encoder" :options="encoderOptions" size="small" :loading="encoderLoading" placeholder="检测中..." />
          </n-form-item>
        </n-grid-item>
        <n-grid-item>
          <n-form-item label="输出名称" label-placement="left" :show-feedback="false">
            <n-input v-model:value="merge.mergeConfig.outputName" size="small" placeholder="merged_output" />
          </n-form-item>
        </n-grid-item>
        <n-grid-item>
          <n-button type="primary" block @click="startMerge" :loading="merge.mergeStatus === 'running'" :disabled="merge.files.length < 2 || merge.mergeStatus === 'running'">▶ 开始合并</n-button>
        </n-grid-item>
        <n-grid-item>
          <div class="switch-row">
            <n-switch v-model:value="unifyResolution" size="small" />
            <span class="switch-label" :style="merge.files.length > 0 ? 'cursor:pointer;text-decoration:underline;color:#2080f0' : ''" @click="merge.files.length > 0 ? openSpecConfig() : null">分辨率/帧率统一</span>
          </div>
        </n-grid-item>
        <n-grid-item>
          <div class="switch-row">
            <n-switch v-model:value="dedupCheck" size="small" />
            <span class="switch-label">去重核验</span>
          </div>
        </n-grid-item>
      </n-grid>
    </n-card>

    <n-card v-if="merge.mergeResult" title="📊 结果" size="small" class="section-card result-card">
      <div class="result-row">
        <div class="result-status">
          <n-icon :size="20" :color="merge.mergeStatus === 'completed' ? '#18a058' : '#d03050'">
            <checkmark-circle-outline v-if="merge.mergeStatus === 'completed'" />
            <close-circle-outline v-else />
          </n-icon>
          <span :class="['result-label', merge.mergeStatus === 'completed' ? 'success' : 'error']">
            {{ merge.mergeStatus === 'completed' ? '合并成功' : '合并失败' }}
          </span>
        </div>
        <div class="result-meta" v-if="merge.mergeStatus === 'completed' && merge.mergeResult.output_path">
          <n-tag size="tiny" type="success">{{ merge.mergeResult.output_name || outputName }}</n-tag>
          <n-tag size="tiny" v-if="merge.mergeResult.output_size_mb">{{ merge.mergeResult.output_size_mb }} MB</n-tag>
          <n-tag size="tiny" type="info" v-if="merge.mergeResult.output_resolution">{{ merge.mergeResult.output_resolution }}</n-tag>
          <n-tag size="tiny" type="info" v-if="merge.mergeResult.output_fps">{{ merge.mergeResult.output_fps }}fps</n-tag>
        </div>
        <div class="result-actions">
          <n-button v-if="merge.mergeStatus === 'completed' && merge.mergeResult?.output_path" size="small" type="primary" @click="openFile">
            <template #icon><n-icon><play-outline /></n-icon></template>
            打开文件
          </n-button>
          <n-button v-if="merge.mergeStatus === 'completed'" size="small" secondary @click="openOutput">
            <template #icon><n-icon><folder-open-outline /></n-icon></template>
            打开位置
          </n-button>
          <n-button v-if="merge.mergeStatus === 'completed' && merge.mergeResult?.output_path" size="small" text @click="copyPath">
            <template #icon><n-icon><copy-outline /></n-icon></template>
            复制地址
          </n-button>
          <n-tag v-if="merge.jobId" type="info" size="small">Job: {{ merge.jobId.slice(0,8) }}</n-tag>
        </div>
      </div>
      <div v-if="merge.mergeStatus !== 'completed' && merge.mergeResult?.stderr" class="result-error">
        {{ merge.mergeResult.stderr }}
      </div>
    </n-card>

    <!-- Spec Config/Verify Modal (dual-mode) -->
    <n-modal v-model:show="showSpecModal" preset="card" :title="specMode === 'config' ? '🎯 分辨率/帧率统一配置' : '⚠️ 分辨率/帧率不一致'" style="max-width:720px" :mask-closable="false">
      <!-- A/B/C 单选 -->
      <n-radio-group v-model:value="specParamMode" style="margin-bottom:14px">
        <n-space>
          <n-radio value="A">沿用原有参数</n-radio>
          <n-radio value="B">选择通用特征</n-radio>
          <n-radio value="C">自定义</n-radio>
        </n-space>
      </n-radio-group>

      <!-- 选项A：原始视频参数 combos -->
      <div class="param-section" :class="{ 'param-section--disabled': specParamMode !== 'A' }">
        <n-text depth="3" style="font-size:12px;font-weight:600;display:block;margin-bottom:4px">选择目标参数（来自原始视频）：</n-text>
                <n-text v-if="specCombos.length === 0" depth="3" style="font-size:12px;color:#999;display:block;margin-bottom:8px">
          {{ merge.files.length === 0 ? '请先添加视频文件' : (isFetchingMeta ? '正在获取视频元数据...' : '未检测到有效的视频参数') }}
        </n-text>
        <div class="spec-combo-list" v-else>
          <n-radio-group v-model:value="specSelectedKey">
            <div v-for="(combo, idx) in specCombos" :key="idx" class="spec-combo-row">
              <n-radio :value="combo.key" class="spec-combo-radio" :disabled="specParamMode !== 'A'">
                <span class="combo-res">{{ combo.resolution }}</span>
                <span class="combo-fps">{{ combo.fps }}fps</span>
                <n-tag size="tiny" :type="combo.count >= 2 ? 'info' : 'default'" style="margin-left:8px">{{ combo.count }}个文件</n-tag>
              </n-radio>
            </div>
          </n-radio-group>
        </div>
      </div>

      <!-- 选项B：通用特征（画幅 → 分辨率 → 帧率） -->
      <div class="param-section" :class="{ 'param-section--disabled': specParamMode !== 'B' }">
        <n-text depth="3" style="font-size:12px;font-weight:600;display:block">画幅比例：</n-text>
        <n-space style="margin-top:4px">
          <n-button
            v-for="a in ASPECT_RATIOS" :key="a.key"
            size="tiny"
            :type="specAspect === a.key ? 'info' : 'secondary'"
            @click="specAspect = a.key"
            :disabled="specParamMode !== 'B'"
          >{{ a.label }}</n-button>
        </n-space>
        <div v-if="availableResolutions.length" style="margin-top:8px">
          <n-text depth="3" style="font-size:12px;font-weight:600">分辨率：</n-text>
          <n-space style="margin-top:4px">
            <n-button
              v-for="r in availableResolutions" :key="r.key"
              size="tiny"
              :type="specResPreset === r.key ? 'primary' : 'secondary'"
              @click="specResPreset = r.key"
              :disabled="specParamMode !== 'B'"
            >{{ r.label }}<span style="opacity:0.5;margin-left:2px">({{ r.w }}×{{ r.h }})</span></n-button>
          </n-space>
        </div>
        <div style="margin-top:8px">
          <n-text depth="3" style="font-size:12px;font-weight:600">帧率：</n-text>
          <n-space style="margin-top:4px">
            <n-button
              v-for="f in CASCADE_FPS_OPTIONS" :key="f"
              size="tiny"
              :type="specCustomFps === f ? 'primary' : 'secondary'"
              @click="specCustomFps = f"
              :disabled="specParamMode !== 'B'"
            >{{ f }}fps</n-button>
          </n-space>
        </div>
      </div>

      <!-- 选项C：自定义参数 -->
      <div class="param-section" :class="{ 'param-section--disabled': specParamMode !== 'C' }">
        <n-text depth="3" style="font-size:12px;font-weight:600;display:block;margin-bottom:4px">自定义参数（全局应用）：</n-text>
        <div class="spec-custom-row">
          <n-input-number v-model:value="specCustomW" :min="1" :max="7680" placeholder="宽" size="small" style="width:80px" :disabled="specParamMode !== 'C'" />
          <span style="margin:0 4px;color:#999">×</span>
          <n-input-number v-model:value="specCustomH" :min="1" :max="4320" placeholder="高" size="small" style="width:80px" :disabled="specParamMode !== 'C'" />
          <span style="margin:0 8px;color:#999">|</span>
          <n-select
            v-model:value="specCustomFps"
            :options="fpsSelectOptions"
            size="small"
            style="width:90px"
            placeholder="帧率"
            :disabled="specParamMode !== 'C'"
          />
        </div>
      </div>

      <template #action>
        <n-button @click="onCancelSpec">取消</n-button>
        <n-button type="primary" @click="onConfirmSpec">✅ 确定</n-button>
      </template>
    </n-modal>

    <!-- Duplicate Check Modal (dedup-only) -->
    <n-modal v-model:show="showDupModal" preset="card" title="检测到重复文件" style="max-width:800px" :mask-closable="false">
      <div v-for="(group, gidx) in dupGroups" :key="gidx" class="dup-group">
        <n-divider v-if="gidx > 0" />
        <p class="dup-group-title">重复组 {{ gidx + 1 }} — 请选择保留文件：</p>
        <n-radio-group v-model:value="dupKeep[gidx]">
          <div v-for="item in group" :key="item.index" class="dup-entry">
            <n-radio :value="item.index" :label="item.index">
              #{{ item.index + 1 }} {{ item.name }}
            </n-radio>
            <span class="dup-path">{{ item.path }}</span>
            <div class="dup-match-detail">
              <span v-for="(m, mi) in item.match_detail" :key="mi" class="dup-match-tag">
                与 #{{ m.with_index + 1 }} {{ m.with_name }} 匹配: {{ m.fields.join(', ') }}
              </span>
            </div>
          </div>
        </n-radio-group>
      </div>
      <template #action>
        <n-button @click="showDupModal = false">取消</n-button>
        <n-button type="primary" @click="onConfirmDup">✅ 去重并开始合并</n-button>
      </template>
    </n-modal>

    <!-- Unified Modal (dedup + spec) -->
    <n-modal v-model:show="showUnifiedModal" preset="card" title="📋 合并前核验" style="max-width:850px" :mask-closable="false">
      <!-- Step ❶ -->
      <n-text depth="3" style="font-size:13px;font-weight:600;display:block;margin-bottom:8px">❶ 去重核验</n-text>
      <div v-for="(group, gidx) in unifiedDedupGroups" :key="gidx" class="dup-group">
        <n-divider v-if="gidx > 0" />
        <p class="dup-group-title">重复组 {{ gidx + 1 }} — 请选择保留文件：</p>
        <n-radio-group v-model:value="unifiedDupKeep[gidx]">
          <div v-for="item in group" :key="item.index" class="dup-entry">
            <n-radio :value="item.index" :label="item.index">
              #{{ item.index + 1 }} {{ item.name }}
            </n-radio>
            <span class="dup-path">{{ item.path }}</span>
          </div>
        </n-radio-group>
      </div>

      <n-divider />

      <!-- Step ❷ -->
      <n-text depth="3" style="font-size:13px;font-weight:600;display:block;margin-bottom:8px">❷ 分辨率/帧率统一</n-text>

      <!-- A/B/C 单选 -->
      <n-radio-group v-model:value="specParamMode" style="margin-bottom:14px">
        <n-space>
          <n-radio value="A">沿用原有参数</n-radio>
          <n-radio value="B">选择通用特征</n-radio>
          <n-radio value="C">自定义</n-radio>
        </n-space>
      </n-radio-group>

      <!-- 选项A：原始视频参数 combos -->
      <div class="param-section" :class="{ 'param-section--disabled': specParamMode !== 'A' }">
        <n-text depth="3" style="font-size:12px;font-weight:600;display:block;margin-bottom:4px">选择目标参数（来自原始视频）：</n-text>
                <n-text v-if="specCombos.length === 0" depth="3" style="font-size:12px;color:#999;display:block;margin-bottom:8px">
          {{ merge.files.length === 0 ? '请先添加视频文件' : (isFetchingMeta ? '正在获取视频元数据...' : '未检测到有效的视频参数') }}
        </n-text>
        <div class="spec-combo-list" v-else>
          <n-radio-group v-model:value="specSelectedKey">
            <div v-for="(combo, idx) in specCombos" :key="idx" class="spec-combo-row">
              <n-radio :value="combo.key" class="spec-combo-radio" :disabled="specParamMode !== 'A'">
                <span class="combo-res">{{ combo.resolution }}</span>
                <span class="combo-fps">{{ combo.fps }}fps</span>
                <n-tag size="tiny" :type="combo.count >= 2 ? 'info' : 'default'" style="margin-left:8px">{{ combo.count }}个文件</n-tag>
              </n-radio>
            </div>
          </n-radio-group>
        </div>
      </div>

      <!-- 选项B：通用特征（画幅 → 分辨率 → 帧率） -->
      <div class="param-section" :class="{ 'param-section--disabled': specParamMode !== 'B' }">
        <n-text depth="3" style="font-size:12px;font-weight:600;display:block">画幅比例：</n-text>
        <n-space style="margin-top:4px">
          <n-button
            v-for="a in ASPECT_RATIOS" :key="a.key"
            size="tiny"
            :type="specAspect === a.key ? 'info' : 'secondary'"
            @click="specAspect = a.key"
            :disabled="specParamMode !== 'B'"
          >{{ a.label }}</n-button>
        </n-space>
        <div v-if="availableResolutions.length" style="margin-top:8px">
          <n-text depth="3" style="font-size:12px;font-weight:600">分辨率：</n-text>
          <n-space style="margin-top:4px">
            <n-button
              v-for="r in availableResolutions" :key="r.key"
              size="tiny"
              :type="specResPreset === r.key ? 'primary' : 'secondary'"
              @click="specResPreset = r.key"
              :disabled="specParamMode !== 'B'"
            >{{ r.label }}<span style="opacity:0.5;margin-left:2px">({{ r.w }}×{{ r.h }})</span></n-button>
          </n-space>
        </div>
        <div style="margin-top:8px">
          <n-text depth="3" style="font-size:12px;font-weight:600">帧率：</n-text>
          <n-space style="margin-top:4px">
            <n-button
              v-for="f in CASCADE_FPS_OPTIONS" :key="f"
              size="tiny"
              :type="specCustomFps === f ? 'primary' : 'secondary'"
              @click="specCustomFps = f"
              :disabled="specParamMode !== 'B'"
            >{{ f }}fps</n-button>
          </n-space>
        </div>
      </div>

      <!-- 选项C：自定义参数 -->
      <div class="param-section" :class="{ 'param-section--disabled': specParamMode !== 'C' }">
        <n-text depth="3" style="font-size:12px;font-weight:600;display:block;margin-bottom:4px">自定义参数（全局应用）：</n-text>
        <div class="spec-custom-row">
          <n-input-number v-model:value="specCustomW" :min="1" :max="7680" placeholder="宽" size="small" style="width:80px" :disabled="specParamMode !== 'C'" />
          <span style="margin:0 4px;color:#999">×</span>
          <n-input-number v-model:value="specCustomH" :min="1" :max="4320" placeholder="高" size="small" style="width:80px" :disabled="specParamMode !== 'C'" />
          <span style="margin:0 8px;color:#999">|</span>
          <n-select
            v-model:value="specCustomFps"
            :options="fpsSelectOptions"
            size="small"
            style="width:90px"
            placeholder="帧率"
            :disabled="specParamMode !== 'C'"
          />
        </div>
      </div>

      <n-divider />

      <!-- Step ❸ -->
      <n-text depth="3" style="font-size:13px;font-weight:600;display:block">❸ 开始合并</n-text>
      <n-text depth="3" style="font-size:12px">确认以上参数后点击"确认并合并"按钮</n-text>

      <template #action>
        <n-button @click="onCancelUnified">取消</n-button>
        <n-button type="primary" @click="onConfirmUnified">✅ 确认并合并</n-button>
      </template>
    </n-modal>
  </div>
</template>

<script setup>
import { NCard, NGrid, NGridItem, NFormItem, NSlider, NSelect, NInput, NButton, NAlert, NTag, NIcon, NSwitch, NTooltip, NModal, NTable, NRadioGroup, NRadio, NDivider, NInputNumber, NSpace, NText, useMessage } from 'naive-ui'
import { CheckmarkCircleOutline, CloseCircleOutline, FolderOpenOutline, PlayOutline, CopyOutline, HelpCircleOutline } from '@vicons/ionicons5'
import { useMergeStore } from '../stores/merge.js'
import { useAppStore } from '../stores/app.js'
import { ref, computed, watch, onMounted } from 'vue'
import FileSourceCard from './FileSourceCard.vue'

const merge = useMergeStore()
const app = useAppStore()
const message = useMessage()
const presetOptions = merge.presets.map(p => ({ label: p, value: p }))

// ── Encoder Options ──
const encoderLoading = ref(false)
const encoderOptions = ref([])
const encoderLoaded = ref(false)
async function loadEncoders() {
  if (encoderLoaded.value) return
  encoderLoading.value = true
  try {
    const r = await window.vbt?.api.hwEncoders()
    if (r?.ok && r.all_encoders) {
      encoderOptions.value = r.all_encoders.map(e => ({
        label: e.label, value: e.id,
      }))
      // Set default to recommended encoder
      if (r.default_encoder && !merge.mergeConfig.encoder) {
        merge.mergeConfig.encoder = r.default_encoder
      }
      encoderLoaded.value = true
    }
  } catch { /* ignore */ }
  finally { encoderLoading.value = false }
}

const outputName = computed(() => {
  const p = merge.mergeResult?.output_path
  return p ? p.split(/[/\\]/).pop() : ''
})

// ── Switches ──
const unifyResolution = ref(false)
const dedupCheck = ref(true)

// ── Spec Config/Verify Modal (dual-mode) ──
const showSpecModal = ref(false)
const specMode = ref('config')       // 'config' | 'verify'
const specCombos = ref([])           // [{key, resolution, fps, count, files}]
const specParamMode = ref('B')  // 'A'=沿用原有参数 | 'B'=选择通用特征 | 'C'=自定义
const specSelectedKey = ref('')
const specCustomW = ref(1920)
const specCustomH = ref(1080)
const specCustomFps = ref(25)  // default 25fps
let specResolve = null

// ── P1: 元数据缓存 + 默认参数自动计算 ──
const specMetaCache = ref(new Map())  // path → { width, height, fps } | { error: true }
const isFetchingMeta = ref(false)
const defaultSpec = ref(null)         // { combos:[...], defaultKey:'', totalWithMeta:N }

// ── M3: Aspect Ratio → Resolution → Framerate Cascade ──
const specAspect = ref('9:16')     // B mode default
const specResPreset = ref('1080x1920')  // B mode default: 9:16 1080p

const ASPECT_RATIOS = [
  { key: '16:9', label: '📺 16:9' },
  { key: '9:16', label: '📱 9:16' },
  { key: '4:3', label: '🖼️ 4:3' },
  { key: '3:4', label: '📱 3:4' },
]

const CASCADE_RESOLUTIONS = {
  '16:9': [
    { key: '3840x2160', label: '4K', w: 3840, h: 2160 },
    { key: '2560x1440', label: '2K', w: 2560, h: 1440 },
    { key: '1920x1080', label: '1080p', w: 1920, h: 1080 },
    { key: '1280x720', label: '720p', w: 1280, h: 720 },
    { key: '854x480', label: '480p', w: 854, h: 480 },
  ],
  '9:16': [
    { key: '2160x3840', label: '4K', w: 2160, h: 3840 },
    { key: '1440x2560', label: '2K', w: 1440, h: 2560 },
    { key: '1080x1920', label: '1080p', w: 1080, h: 1920 },
    { key: '720x1280', label: '720p', w: 720, h: 1280 },
    { key: '480x854', label: '480p', w: 480, h: 854 },
  ],
  '4:3': [
    { key: '1440x1080', label: '1440×1080', w: 1440, h: 1080 },
    { key: '1024x768', label: 'XGA', w: 1024, h: 768 },
    { key: '960x720', label: '960×720', w: 960, h: 720 },
    { key: '640x480', label: 'VGA', w: 640, h: 480 },
  ],
  '3:4': [
    { key: '1080x1440', label: '1080×1440', w: 1080, h: 1440 },
    { key: '768x1024', label: 'XGA', w: 768, h: 1024 },
    { key: '720x960', label: '720×960', w: 720, h: 960 },
    { key: '480x640', label: 'VGA', w: 480, h: 640 },
  ],
}

const CASCADE_FPS_OPTIONS = [24, 25, 30, 60]

const availableResolutions = computed(() => {
  if (!specAspect.value) return []
  return CASCADE_RESOLUTIONS[specAspect.value] || []
})

const fpsSelectOptions = computed(() => CASCADE_FPS_OPTIONS.map(f => ({
  label: `${f}fps`, value: f
})))

// Cascade: aspect change → reset resolution
watch(specAspect, () => { specResPreset.value = '' })
// Resolution pick → sync width/height to custom inputs
watch(specResPreset, (val) => {
  if (!val) {
    if (specAspect.value) {
      // Use first (highest) resolution of current aspect as fallback
      const resolutions = CASCADE_RESOLUTIONS[specAspect.value]
      if (resolutions && resolutions.length > 0) {
        specCustomW.value = resolutions[0].w
        specCustomH.value = resolutions[0].h
      }
    }
    return
  }
  const all = Object.values(CASCADE_RESOLUTIONS).flat()
  const found = all.find(r => r.key === val)
  if (found) { specCustomW.value = found.w; specCustomH.value = found.h }
})

const commonPresets = [
  { label: '4K (3840×2160 30fps)', w: 3840, h: 2160, fps: 30 },
  { label: '1080p (1920×1080 30fps)', w: 1920, h: 1080, fps: 30 },
  { label: '1080p 60fps', w: 1920, h: 1080, fps: 60 },
  { label: '720p (1280×720 30fps)', w: 1280, h: 720, fps: 30 },
  { label: '720p 60fps', w: 1280, h: 720, fps: 60 },
]

// ── Duplicate Modal ──
const dupWarning = ref(null)  // null | { count, groups } — auto-detect result
const showDupModal = ref(false)
const dupGroups = ref([])
const dupKeep = ref({})
let dupResolve = null

// ── Unified Modal (dedup + spec) ──
const showUnifiedModal = ref(false)
const unifiedDedupGroups = ref([])
const unifiedDupKeep = ref({})
let unifiedResolve = null

// ── File change tracking ──
let _prevFileCount = 0

// ═══════════════════════════════════════════════
//  Watchers
// ═══════════════════════════════════════════════

// Switch ON → use saved config when available, toast only if nothing is configured
watch(unifyResolution, (val) => {
  if (!val) return
  if (merge.sortOrder.length === 0) return
  // Phase 3: if saved config exists, use it silently
  const hasSaved = specParamMode.value && (specSelectedKey.value || specCustomW.value > 0)
  if (hasSaved || defaultSpec.value?.combos?.length) return
  message.info('分辨率/帧率统一已启用，使用默认参数')
})

// New files added → turn switch OFF + toast
watch(() => merge.sortOrder.length, (newLen, oldLen) => {
  if (newLen > oldLen && oldLen > 0 && unifyResolution.value) {
    unifyResolution.value = false
    message.info('已添加新视频，分辨率/帧率统一设置已关闭，请重新开启')
  }
})

// ── P0: 文件列表变化时自动触发去重检测 ──
watch(
  () => [...merge.sortOrder],
  async (newOrder) => {
    if (newOrder.length < 2) { dupWarning.value = null; return }
    try {
      const result = await window.vbt?.api.detectDuplicates({ files: newOrder })
      if (result?.has_duplicates) {
        const cnt = result.duplicate_groups?.reduce((s, g) => s + g.length - 1, 0) || 0
        dupWarning.value = { count: cnt, groups: result.duplicate_groups }
      } else {
        dupWarning.value = null
      }
    } catch { dupWarning.value = null }
  }
)

// ── P1: 视频列表变化时自动计算默认参数 ──
watch(
  () => [...merge.sortOrder].sort().join(','),
  async () => {
    if (merge.sortOrder.length === 0) {
      specMetaCache.value = new Map()
      defaultSpec.value = null
      return
    }
    await fetchMissingMeta()
    computeDefaultFromCache()
  },
  { immediate: true }
)


// ═══════════════════════════════════════════════
//  P1: 元数据自动获取 + 默认参数统计
// ═══════════════════════════════════════════════

async function fetchMissingMeta() {
  const files = merge.sortOrder
  if (files.length === 0) return
  const missing = files.filter(f => {
    const cached = specMetaCache.value.get(f.path || f)
    return !cached || cached.error
  })
  if (missing.length === 0) return
  isFetchingMeta.value = true
  try {
    const paths = missing.map(f => f.path || f)
    const r = await window.vbt?.api.metaBind({ files: paths })
    if (r?.ok && r.bound) {
      for (const [p, info] of Object.entries(r.bound)) {
        if (info && !info.error) {
          specMetaCache.value.set(p, { width: info.width || 0, height: info.height || 0, fps: info.fps || 0 })
        } else {
          specMetaCache.value.set(p, { error: true })
        }
      }
    }
    for (const p of paths) {
      if (!specMetaCache.value.has(p)) specMetaCache.value.set(p, { error: true })
    }
  } catch (e) {
    app.addLog(`元数据获取失败: ${e.message}`, 'warning')
  } finally {
    isFetchingMeta.value = false
  }
}

function computeDefaultFromCache() {
  const files = merge.sortOrder
  const comboMap = new Map()
  let totalWithMeta = 0
  for (const f of files) {
    const p = f.path || f
    const meta = specMetaCache.value.get(p)
    if (!meta || meta.error) continue
    const res = meta.width && meta.height ? `${meta.width}x${meta.height}` : null
    const fps = meta.fps && meta.fps > 0 ? meta.fps : null
    if (!res && !fps) continue
    const key = `${res || '?'}:${fps || 0}`
    if (!comboMap.has(key)) {
      comboMap.set(key, { key, resolution: res || '?', fps: fps || 0, count: 0 })
    }
    comboMap.get(key).count++
    totalWithMeta++
  }
  const combos = [...comboMap.values()].sort((a, b) => b.count - a.count)
  let defaultKey = ''
  if (combos.length > 0) {
    const maxCount = combos[0].count
    const topCombos = combos.filter(c => c.count === maxCount)
    const pick = topCombos[Math.floor(Math.random() * topCombos.length)]
    defaultKey = pick.key
  }
  defaultSpec.value = { combos, defaultKey, totalWithMeta }
}

// ═══════════════════════════════════════════════
//  Spec Config — build combo list + open modal
// ═══════════════════════════════════════════════

function buildSpecCombos(specResult) {
  const comboMap = new Map()
  for (const f of specResult.files) {
    if (f.error) continue
    const key = `${f.resolution}:${f.fps}`
    if (!comboMap.has(key)) {
      comboMap.set(key, {
        key,
        resolution: f.resolution || '?',
        fps: f.fps || 0,
        count: 0,
        files: [],
      })
    }
    const c = comboMap.get(key)
    c.count++
    c.files.push(f)
  }
  const combos = [...comboMap.values()].sort((a, b) => b.count - a.count)
  // Find the most-common combo (if tie, random)
  let defaultKey = ''
  if (combos.length > 0) {
    const maxCount = combos[0].count
    const topCombos = combos.filter(c => c.count === maxCount)
    const pick = topCombos[Math.floor(Math.random() * topCombos.length)]
    defaultKey = pick.key
  }
  return { combos, defaultKey }
}

async function openSpecConfig() {
  const files = [...merge.sortOrder]
  if (files.length === 0) {
    unifyResolution.value = false
    return
  }
  
  // P1: Use cached spec combos, fallback to API
  let combos, defaultKey
  if (defaultSpec.value?.combos?.length > 0) {
    combos = defaultSpec.value.combos
    defaultKey = defaultSpec.value.defaultKey
  } else {
    app.addLog('获取视频分辨率/帧率参数...')
    try {
      const r = await window.vbt?.api.checkVideoSpecs({ files })
      if (!r?.ok) { message.error('获取视频参数失败'); unifyResolution.value = false; return }
      const result = buildSpecCombos(r)
      combos = result.combos
      defaultKey = result.defaultKey
    } catch (e) {
      message.error('获取视频参数失败: ' + (e.message || ''))
      unifyResolution.value = false
      return
    }
  }
  
  specCombos.value = combos
  specMode.value = 'config'
  specSelectedKey.value = defaultKey
  // Phase 3: keep saved mode if already set, otherwise default
  const validModes = ['A', 'B', 'C']
  if (!validModes.includes(specParamMode.value)) specParamMode.value = 'A'
  if (!specCustomW.value) { specCustomW.value = 1080; specCustomH.value = 1920; specCustomFps.value = 25 }
  if (!specAspect.value) specAspect.value = '9:16'
  if (!specResPreset.value) specResPreset.value = '1080x1920'
  showSpecModal.value = true
  app.addLog('检测到 ${combos.length} 种参数组合')
}

function applyPreset(p) {
  specCustomW.value = p.w
  specCustomH.value = p.h
  specCustomFps.value = p.fps
}

// ═══════════════════════════════════════════════
//  startMerge — with unified dialog
// ═══════════════════════════════════════════════

async function startMerge() {
  if (merge.files.length < 2) return
  let sortOrder = [...merge.sortOrder]

  // ── Run both checks in parallel ──
  const [dedupR, specR] = await Promise.allSettled([
    dedupCheck.value ? window.vbt?.api.detectDuplicates({ files: sortOrder }) : Promise.resolve(null),
    unifyResolution.value ? window.vbt?.api.checkVideoSpecs({ files: sortOrder }) : Promise.resolve(null),
  ])

  const dedupResult = dedupR.status === 'fulfilled' ? dedupR.value : null; if (dedupCheck.value && dedupR.status !== 'fulfilled') { message.error('去重检测失败'); app.addLog(`去重检测失败: ${dedupR.reason?.message || dedupR.reason}`, 'error') }
  const specResult = specR.status === 'fulfilled' ? specR.value : null; if (unifyResolution.value && specR.status !== 'fulfilled') { message.error('视频参数检测失败'); app.addLog(`视频参数检测失败: ${specR.reason?.message || specR.reason}`, 'error') }
  const hasDup = dedupResult?.has_duplicates
  const specMismatch = specResult && !specResult.uniform

  // ── Case A: Both dedup + spec mismatch → unified dialog ──
  if (hasDup && specMismatch) {
    unifiedDedupGroups.value = dedupResult.duplicate_groups
    unifiedDupKeep.value = {}
    for (let i = 0; i < dedupResult.duplicate_groups.length; i++) {
      unifiedDupKeep.value[i] = dedupResult.duplicate_groups[i][0].index
    }
    const { combos, defaultKey } = buildSpecCombos(specResult)
    specCombos.value = combos
    specSelectedKey.value = defaultKey
    specParamMode.value = 'B'
    specCustomW.value = 1080; specCustomH.value = 1920; specCustomFps.value = 25
    specAspect.value = '9:16'; specResPreset.value = '1080x1920'
    showUnifiedModal.value = true
    await new Promise(resolve => { unifiedResolve = resolve })
    // User confirmed — apply dedup filter
    const removeSet = new Set()
    for (let g = 0; g < unifiedDedupGroups.value.length; g++) {
      const keep = unifiedDupKeep.value[g]
      for (const item of unifiedDedupGroups.value[g]) {
        if (item.index !== keep) removeSet.add(item.index)
      }
    }
    const removed = sortOrder.filter((_, idx) => removeSet.has(idx))
    // Track removed paths for FileSourceCard red styling
    merge.dedupRemoved = new Set([...removed.map(r => r.path || r)])
    sortOrder = sortOrder.filter((_, idx) => !removeSet.has(idx))
    if (removed.length > 0) {
      app.addLog(`去重完成: 移除 ${removed.length} 个重复文件`)
      message.info(`已移除 ${removed.length} 个重复文件`)
    }
    if (sortOrder.length < 2) { message.warning('去重后文件数不足 2 个，无法合并'); return }
    return executeMerge(sortOrder)
  }

  // ── Case B: Dedup only ──
  if (hasDup) {
    dupGroups.value = dedupResult.duplicate_groups
    dupKeep.value = {}
    for (let i = 0; i < dedupResult.duplicate_groups.length; i++) {
      dupKeep.value[i] = dedupResult.duplicate_groups[i][0].index
    }
    showDupModal.value = true
    await new Promise(resolve => { dupResolve = resolve })
    const removeSet = new Set()
    for (let g = 0; g < dupGroups.value.length; g++) {
      const keep = dupKeep.value[g]
      for (const item of dupGroups.value[g]) {
        if (item.index !== keep) removeSet.add(item.index)
      }
    }
    const removed = sortOrder.filter((_, idx) => removeSet.has(idx))
    // Track removed paths for FileSourceCard red styling
    merge.dedupRemoved = new Set([...removed.map(r => r.path || r)])
    sortOrder = sortOrder.filter((_, idx) => !removeSet.has(idx))
    if (removed.length > 0) {
      app.addLog(`去重完成: 移除 ${removed.length} 个重复文件`)
      message.info(`已移除 ${removed.length} 个重复文件`)
    }
    if (sortOrder.length < 2) { message.warning('去重后文件数不足 2 个，无法合并'); return }
    return executeMerge(sortOrder)
  }

  // ── Case C: Spec mismatch only ──
  if (specMismatch) {
    const { combos, defaultKey } = buildSpecCombos(specResult)
    specCombos.value = combos
    specMode.value = 'verify'
    specSelectedKey.value = defaultKey
    specParamMode.value = 'B'
    specCustomW.value = 1080; specCustomH.value = 1920; specCustomFps.value = 25
    specAspect.value = '9:16'; specResPreset.value = '1080x1920'
    showSpecModal.value = true
    await new Promise(resolve => { specResolve = resolve })
    return executeMerge(sortOrder)
  }

  // ── Case D: Neither → merge directly ──
  if (dedupCheck.value) app.addLog('去重核验通过: 无重复文件')
  if (unifyResolution.value) app.addLog('分辨率/帧率核验通过: 全部一致')
  return executeMerge(sortOrder)
}

// ═══════════════════════════════════════════════
//  Resolve target resolution & framerate
// ═══════════════════════════════════════════════

function resolveTargetParams() {
  let targetW = null, targetH = null, targetFps = null

  if (!unifyResolution.value) {
    // Keep original params (no unification)
    return { targetW, targetH, targetFps }
  }

  if (specParamMode.value === 'A' && specSelectedKey.value) {
    // A: parse combo key "WxH:fps" from original video params
    const parts = specSelectedKey.value.split(':')
    const res = (parts[0] || '?x?').split('x')
    targetW = parseInt(res[0]) || null
    targetH = parseInt(res[1]) || null
    targetFps = parseFloat(parts[1]) || null
    if (targetW && targetH) app.addLog(`目标分辨率(沿用): ${targetW}x${targetH}, 目标帧率: ${targetFps}fps`)
    return { targetW, targetH, targetFps }
  }

  // B: cascade or C: custom — both use specCustomW/H/Fps
  targetW = specCustomW.value || null
  targetH = specCustomH.value || null
  targetFps = specCustomFps.value || null
  const modeLabel = specParamMode.value === 'B' ? '通用特征' : '自定义'
  if (targetW && targetH) app.addLog(`目标分辨率(${modeLabel}): ${targetW}x${targetH}, 目标帧率: ${targetFps}fps`)
  return { targetW, targetH, targetFps }
}

// ═══════════════════════════════════════════════
//  Execute Merge
// ═══════════════════════════════════════════════

async function executeMerge(sortOrder) {
  const { targetW, targetH, targetFps } = resolveTargetParams()

  // Reset state for new merge (keep previous result until new one arrives)
  merge.mergeStatus = 'running'; merge.mergeProgress = 0; merge.jobId = null
  app.addLog('开始合并...')
  const payload = JSON.parse(JSON.stringify({
    directories: [], extra_files: sortOrder, sort_order: sortOrder,
    output_name: merge.mergeConfig.outputName || 'merged',
    preset: merge.mergeConfig.preset, crf: merge.mergeConfig.crf,
    encoder: merge.mergeConfig.encoder || 'libx264',
    target_width: targetW, target_height: targetH, target_fps: targetFps,
  }))
  app.addLog(`待合并: ${sortOrder.length} 个文件`, 'info')
  try {
    const startResp = await window.vbt?.api.mergeAll(payload)
    if (!startResp?.ok || !startResp?.job_id) {
      merge.mergeStatus = 'failed'; merge.mergeResult = { stderr: startResp?.stderr || '未能获取 job_id' }
      app.addLog(`合并失败: ${merge.mergeResult.stderr}`, 'error'); return
    }
    merge.jobId = startResp.job_id
    app.processingJob = { jobId: startResp.job_id, stage: '处理中', progress: 0 }
    app.addLog(`Job: ${startResp.job_id} 处理中...`)

    await new Promise((resolve) => {
      app.pollJob(startResp.job_id, {
        onUpdate: (jr) => { merge.mergeProgress = jr.progress || 0 },
        onDone: (jr) => {
          merge.mergeStatus = jr.status === 'completed' ? 'completed' : 'failed'
          merge.mergeResult = { output_path: jr.output_path, stderr: jr.stderr }
          if (jr.status === 'completed') {
            app.addLog(`合并完成! ${jr.output_path}`); message.success('合并完成!')
          } else {
            app.addLog(`合并失败: ${jr.stderr || ''}`, 'error'); message.error('合并失败')
          }
          resolve()
        },
        onError: (err) => {
          merge.mergeStatus = 'failed'
          merge.mergeResult = { stderr: err.message || '轮询异常' }
          app.addLog(`合并异常: ${err.message}`, 'error')
          resolve()
        }
      })
    })
  } catch (e) {
    merge.mergeStatus = 'failed'; merge.mergeResult = { stderr: e.message }; app.processingJob = null
    app.addLog(`合并异常: ${e.message}`, 'error')
  }
}

// ═══════════════════════════════════════════════
//  Modal Handlers
// ═══════════════════════════════════════════════

function onConfirmSpec() {
  if (specMode.value === 'config') {
    const modeLabels = { A: '沿用原有参数', B: '通用特征', C: '自定义' }
    app.addLog(`分辨率/帧率统一已配置: ${modeLabels[specParamMode.value] || specParamMode.value}`)
  }
  saveMergeConfig()
  message.success('分辨率/帧率配置已保存')
  showSpecModal.value = false
  if (specResolve) { specResolve(true); specResolve = null }
}

function onCancelSpec() {
  if (specMode.value === 'config') {
    // Opening config dialog and cancelling → turn switch back off
    unifyResolution.value = false
  }
  showSpecModal.value = false
  if (specResolve) { specResolve(true); specResolve = null }
}

function onConfirmDup() {
  showDupModal.value = false
  if (dupResolve) { dupResolve(true); dupResolve = null }
}

function onConfirmUnified() {
  showUnifiedModal.value = false
  if (unifiedResolve) { unifiedResolve(true); unifiedResolve = null }
}

function onCancelUnified() {
  showUnifiedModal.value = false
  if (unifiedResolve) { unifiedResolve(false); unifiedResolve = null }
}

function openOutput() {
  if (merge.mergeResult?.output_path) window.vbt?.shell.showItemInFolder(merge.mergeResult.output_path)
}

async function copyPath() {
  try {
    await navigator.clipboard.writeText(merge.mergeResult?.output_path || '')
    message.success('地址已复制到剪贴板')
  } catch { message.error('复制失败') }
}

function openFile() {
  if (merge.mergeResult?.output_path) window.vbt?.shell.openPath(merge.mergeResult.output_path)
}

// ── Phase 3: Load & Save merge config ──
async function loadMergeConfig() {
  try {
    const r = await window.vbt?.api.configGet()
    if (r?.ok && r.config?.merge) {
      const mc = r.config.merge
      if (mc.spec_mode) specParamMode.value = mc.spec_mode
      if (mc.spec_selected_key !== undefined) specSelectedKey.value = mc.spec_selected_key
      if (mc.spec_custom) {
        if (mc.spec_custom.width) specCustomW.value = mc.spec_custom.width
        if (mc.spec_custom.height) specCustomH.value = mc.spec_custom.height
        if (mc.spec_custom.fps) specCustomFps.value = mc.spec_custom.fps
        if (mc.spec_custom.aspect) specAspect.value = mc.spec_custom.aspect
        if (mc.spec_custom.preset) specResPreset.value = mc.spec_custom.preset
      }
    }
  } catch {}
}

async function saveMergeConfig() {
  try {
    await window.vbt?.api.configUpdate({
      merge: {
        unify_enabled: unifyResolution.value,
        spec_mode: specParamMode.value,
        spec_selected_key: specSelectedKey.value,
        spec_custom: {
          width: specCustomW.value,
          height: specCustomH.value,
          fps: specCustomFps.value,
          aspect: specAspect.value,
          preset: specResPreset.value,
        },
      },
    })
  } catch (e) { message.error('配置保存失败'); app.addLog(`配置保存失败: ${e.message}`, 'error') }
}

onMounted(() => { loadEncoders(); loadMergeConfig() })
</script>

<style lang="scss" scoped>
.merge-tab { display: flex; flex-direction: column; gap: 12px; max-width: 900px; margin: 0 auto; }
.section-card { border-radius: 10px; }
/* ── CRF Slider ── */
.crf-slider :deep(.n-slider-mark) { transform: translateX(-50%); text-align: center; }
.result-card { border-color: #e8eaed; }
.result-row { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
.result-status { display: flex; align-items: center; gap: 8px; }
.result-meta { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.result-label { font-size: 14px; font-weight: 600; &.success { color: #18a058; } &.error { color: #d03050; } }
.result-actions { display: flex; gap: 8px; align-items: center; }
.result-error { margin-top: 8px; font-size: 12px; color: #999; background: #fff5f5; padding: 8px 12px; border-radius: 6px; white-space: pre-wrap; word-break: break-all; }

/* ── Switches ── */
.switch-row { display: flex; align-items: center; gap: 8px; padding: 6px 0; }
.switch-label { font-size: 12px; color: #333; }

/* ── Spec Combo List ── */
.spec-combo-list { max-height: 220px; overflow-y: auto; }
.spec-combo-row { display: flex; align-items: center; padding: 6px 8px; border: 1px solid #e8eaed; border-radius: 8px; margin-bottom: 6px; transition: all .15s;
  &:hover { border-color: #18a058; background: #f0faf3; }
}
.spec-combo-radio { width: 100%; }
.combo-res { font-size: 14px; font-weight: 600; }
.combo-fps { font-size: 13px; color: #666; margin-left: 8px; }
.spec-custom-row { display: flex; align-items: center; margin-top: 6px; }
.spec-hint { font-size: 12px; color: #999; }
.param-section { transition: opacity 0.2s; }
.param-section--disabled { opacity: 0.4; pointer-events: none; }

/* ── Dup Modal ── */
.dup-group { margin-bottom: 8px; }
.dup-group-title { font-size: 13px; font-weight: 600; margin-bottom: 6px; }
.dup-entry { display: flex; align-items: flex-start; gap: 8px; padding: 4px 0; flex-wrap: wrap; }
.dup-path { font-size: 11px; color: #999; margin-left: 24px; width: 100%; }
.dup-match-detail { width: 100%; margin-left: 24px; }
.dup-match-tag { font-size: 11px; color: #666; background: #f5f5f5; padding: 2px 6px; border-radius: 4px; margin: 2px 4px 2px 0; display: inline-block; }
</style>