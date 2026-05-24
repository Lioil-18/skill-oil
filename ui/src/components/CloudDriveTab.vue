<template>
  <div class="cloud-tab">
    <n-card title="☁️ 云盘" size="small" class="section-card">
      <n-empty description="云盘功能即将上线" style="padding: 48px 0">
        <template #extra>
          <p style="color:#999;font-size:13px;margin-top:8px">支持上传合并后的视频到云存储，支持直接从云盘导入本次程序视频文件</p>
        </template>
      </n-empty>
    </n-card>
  </div>
</template>

<script setup>
import { NCard, NEmpty } from 'naive-ui'
</script>

<style lang="scss" scoped>
.cloud-tab { max-width: 900px; margin: 0 auto; }
.section-card { border-radius: 10px; }
</style>